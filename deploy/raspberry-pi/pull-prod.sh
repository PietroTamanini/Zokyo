#!/usr/bin/env bash
set -Eeuo pipefail

APP_ROOT="${ZOKYO_APP_ROOT:-/home/tamanini/sites/Zokyo}"
GIT_DIR="${ZOKYO_GIT_DIR:-$APP_ROOT/prod.git}"
GIT_REMOTE="${ZOKYO_GIT_REMOTE:-git@github.com:PietroTamanini/Zokyo.git}"
DEPLOY_KEY="${ZOKYO_DEPLOY_KEY:-/home/tamanini/.ssh/zokyo-prod-readonly}"
CURRENT="$APP_ROOT/current"
RELEASES="$APP_ROOT/releases"
STATE_FILE="$APP_ROOT/.prod-deployed-sha"
HEALTH_URL="${ZOKYO_HEALTH_URL:-http://127.0.0.1:8000/readyz}"
PRODUCTION_REF="refs/remotes/origin/prod"

log() { printf '%s\n' "$*"; logger -t zokyo-prod-deploy -- "$*" 2>/dev/null || true; }
fail() { log "ERRO: $*"; exit 1; }

mkdir -p "$APP_ROOT"
exec 9>"$APP_ROOT/.prod-pull.lock"
flock -n 9 || exit 0

[[ -d "$GIT_DIR" ]] || fail "cache Git ausente: $GIT_DIR"
[[ -f "$STATE_FILE" ]] || fail "marcador de produção ausente; configure o bootstrap revisado"
[[ "$(git --git-dir="$GIT_DIR" remote get-url origin)" == "$GIT_REMOTE" ]] || fail "remote Git não corresponde ao repositório privado esperado"

export GIT_TERMINAL_PROMPT=0
export GIT_SSH_COMMAND="${ZOKYO_GIT_SSH_COMMAND:-ssh -i $DEPLOY_KEY -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes}"
git --git-dir="$GIT_DIR" fetch --no-tags --prune origin \
  +refs/heads/prod:"$PRODUCTION_REF"

target="$(git --git-dir="$GIT_DIR" rev-parse "$PRODUCTION_REF^{commit}")"
deployed="$(tr -d '[:space:]' < "$STATE_FILE")"
[[ "$target" =~ ^[0-9a-f]{40}$ ]] || fail "SHA de produção inválido"
[[ "$deployed" =~ ^[0-9a-f]{40}$ ]] || fail "marcador de produção inválido"

if [[ "$target" == "$deployed" ]]; then
  log "Sem mudanças em prod ($target)."
  exit 0
fi

git --git-dir="$GIT_DIR" cat-file -e "$deployed^{commit}" 2>/dev/null || fail "marcador não existe no histórico Git buscado"
git --git-dir="$GIT_DIR" merge-base --is-ancestor "$deployed" "$target" || \
  fail "prod não descende do SHA implantado; recusando force-push ou rollback implícito"

runtime_paths=(
  app
  migrations
  scripts
  config.py
  gunicorn.conf.py
  wsgi.py
  requirements.txt
  requirements-prod.txt
  requirements-prod.lock
)
if git --git-dir="$GIT_DIR" diff --quiet "$deployed" "$target" -- "${runtime_paths[@]}"; then
  runtime_changed=0
else
  runtime_changed=1
fi

if [[ "${ZOKYO_DRY_RUN:-0}" == "1" ]]; then
  if [[ "$runtime_changed" == "1" ]]; then
    log "SIMULAÇÃO: implantaria prod $target porque arquivos de runtime mudaram."
  else
    log "SIMULAÇÃO: avançaria o marcador para $target sem reiniciar; runtime não mudou."
  fi
  exit 0
fi

if [[ "$runtime_changed" == "0" ]]; then
  state_tmp="$STATE_FILE.tmp-$$"
  printf '%s\n' "$target" > "$state_tmp"
  chmod 0640 "$state_tmp"
  mv -Tf -- "$state_tmp" "$STATE_FILE"
  log "prod avançou para $target sem reiniciar; nenhum arquivo de runtime mudou."
  exit 0
fi

[[ -L "$CURRENT" ]] || fail "current precisa ser um symlink de release"
previous_release="$(readlink -f -- "$CURRENT")"
case "$previous_release" in
  "$RELEASES"/*) ;;
  *) fail "release atual está fora de $RELEASES" ;;
esac
[[ -x "$CURRENT/.venv/bin/python" ]] || fail "ambiente Python do release atual ausente"
env_target="$(readlink -f -- "$CURRENT/.env")"
instance_target="$(readlink -f -- "$CURRENT/instance")"
[[ -f "$env_target" && -d "$instance_target" ]] || fail "configuração persistente ou instance ausente"

mkdir -p "$RELEASES" "$APP_ROOT/venvs"
release="$RELEASES/$target"
[[ ! -e "$release" ]] || fail "release já existe, mas não está marcado como ativo; inspeção manual necessária"
temporary_release="$RELEASES/.pending-$target-$$"
deployment_succeeded=0
cleanup() {
  rm -rf -- "$temporary_release"
  if [[ "$deployment_succeeded" != "1" && -d "$release" && "$(readlink -f -- "$CURRENT" 2>/dev/null || true)" != "$release" ]]; then
    rm -rf -- "$release"
  fi
}
trap cleanup EXIT
mkdir "$temporary_release"
git --git-dir="$GIT_DIR" archive --format=tar "$target" | tar --no-same-owner -xf - -C "$temporary_release"
printf '%s\n' "$target" > "$temporary_release/.deploy-revision"
mv -- "$temporary_release" "$release"
ln -s -- "$env_target" "$release/.env"
ln -s -- "$instance_target" "$release/instance"

current_requirements="$(sha256sum "$CURRENT/requirements-prod.lock" | awk '{print $1}')"
target_requirements="$(sha256sum "$release/requirements-prod.lock" | awk '{print $1}')"
if [[ "$current_requirements" == "$target_requirements" ]]; then
  venv_target="$(readlink -f -- "$CURRENT/.venv")"
else
  venv_target="$APP_ROOT/venvs/$target_requirements"
  if [[ ! -x "$venv_target/bin/python" || ! -f "$venv_target/.requirements-ok" ]]; then
    rm -rf -- "$venv_target"
    mkdir -p "$venv_target"
    "$CURRENT/.venv/bin/python" -m venv "$venv_target"
    "$venv_target/bin/python" -m pip install --no-cache-dir --disable-pip-version-check \
      -r "$release/requirements-prod.lock"
    : > "$venv_target/.requirements-ok"
  fi
fi
[[ -x "$venv_target/bin/python" ]] || fail "ambiente Python de destino inválido"
ln -s -- "$venv_target" "$release/.venv"
"$release/.venv/bin/python" -m compileall -q "$release/app"

# Back up the live database with the existing root-owned encrypted backup unit.
sudo -n "$(command -v systemctl)" start zokyo-backup-database.service
(cd "$release" && "$release/.venv/bin/flask" --app wsgi:app db upgrade --directory "$release/migrations")
(cd "$release" && "$release/.venv/bin/flask" --app wsgi:app db check)

next_link="$APP_ROOT/.current-next-$$"
ln -s -- "$release" "$next_link"
mv -Tf -- "$next_link" "$CURRENT"

rollback() {
  log "Healthcheck falhou; voltando o código para $(basename "$previous_release")."
  next_link="$APP_ROOT/.current-rollback-$$"
  ln -s -- "$previous_release" "$next_link"
  mv -Tf -- "$next_link" "$CURRENT"
  sudo -n "$(command -v systemctl)" restart zokyo.service || true
}

if ! sudo -n "$(command -v systemctl)" restart zokyo.service; then
  rollback
  fail "systemd não reiniciou o serviço"
fi

healthy=0
for attempt in $(seq 1 30); do
  if curl --fail --silent --show-error --max-time 4 "$HEALTH_URL" >/dev/null 2>&1; then
    healthy=1
    break
  fi
  sleep 3
done
if [[ "$healthy" != "1" ]]; then
  rollback
  fail "readyz não ficou saudável após 90 segundos; banco não foi revertido"
fi

state_tmp="$STATE_FILE.tmp-$$"
printf '%s\n' "$target" > "$state_tmp"
chmod 0640 "$state_tmp"
mv -Tf -- "$state_tmp" "$STATE_FILE"
deployment_succeeded=1
log "Produção atualizada para $target e readyz respondeu com sucesso."

# Keep six immutable releases, including the active release, for quick rollback.
mapfile -t release_dirs < <(find "$RELEASES" -mindepth 1 -maxdepth 1 -type d \
  -printf '%T@ %p\n' | sort -rn | cut -d' ' -f2-)
for index in "${!release_dirs[@]}"; do
  if (( index >= 6 )) && [[ "${release_dirs[$index]}" != "$release" ]]; then
    rm -rf -- "${release_dirs[$index]}"
  fi
done
