#!/usr/bin/env bash
set -Eeuo pipefail

readonly APP_ROOT=/home/tamanini/sites/Zokyo
readonly APP_USER=tamanini
readonly CURRENT="$APP_ROOT/current"
readonly BOOTSTRAP_SHA=e06252df5ae2368a3bafa16cae51123ec17f2832
readonly DEPLOY_REPOSITORY=git@github.com:PietroTamanini/Zokyo.git
readonly SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

[[ "$EUID" == "0" ]] || { echo 'Execute com sudo.' >&2; exit 1; }
[[ "$(readlink -f -- "$CURRENT")" == "$APP_ROOT/releases/20261120_4b94b78_rootfallback" ]] || {
  echo 'O release ativo não corresponde ao bootstrap revisado; instalação cancelada.' >&2
  exit 1
}
[[ -x "$CURRENT/.venv/bin/python" && -f "$CURRENT/.env" && -d "$CURRENT/instance" ]] || {
  echo 'Venv, configuração ou instance ausente no release atual.' >&2
  exit 1
}

systemctl is-active --quiet zokyo.service || { echo 'zokyo.service não está ativo.' >&2; exit 1; }
systemctl cat zokyo-backup-database.service >/dev/null || {
  echo 'Serviço de backup cifrado não está instalado.' >&2
  exit 1
}

install -d -o "$APP_USER" -g "$APP_USER" -m 0750 "$APP_ROOT/prod.git" "$APP_ROOT/venvs"
install -d -o "$APP_USER" -g "$APP_USER" -m 0700 "/home/$APP_USER/.ssh"
if [[ ! -e "/home/$APP_USER/.ssh/zokyo-prod-readonly" ]]; then
  runuser -u "$APP_USER" -- ssh-keygen -q -t ed25519 -C 'zokyo-prod-readonly@raspberry-pi' \
    -N '' -f "/home/$APP_USER/.ssh/zokyo-prod-readonly"
fi
chown "$APP_USER:$APP_USER" "/home/$APP_USER/.ssh/zokyo-prod-readonly" \
  "/home/$APP_USER/.ssh/zokyo-prod-readonly.pub"
chmod 0600 "/home/$APP_USER/.ssh/zokyo-prod-readonly"
chmod 0644 "/home/$APP_USER/.ssh/zokyo-prod-readonly.pub"

# Trust GitHub's SSH host key only after matching its official API fingerprint.
expected_fingerprint="$(curl --fail --silent --show-error https://api.github.com/meta | \
  python3 -c 'import json,sys; print(json.load(sys.stdin)["ssh_key_fingerprints"]["SHA256_ED25519"])')"
host_key="$(ssh-keyscan -T 8 -t ed25519 github.com 2>/dev/null | awk '$2 == "ssh-ed25519" {print; exit}')"
[[ -n "$host_key" ]] || { echo 'Não foi possível obter a chave SSH do GitHub.' >&2; exit 1; }
host_key_file="$(mktemp /tmp/zokyo-github-hostkey.XXXXXX)"
trap 'rm -f -- "$host_key_file"' EXIT
printf '%s\n' "$host_key" | awk '{print $2, $3}' > "$host_key_file"
actual_fingerprint="$(ssh-keygen -lf "$host_key_file" -E sha256 | awk '{print $2}' | sed 's/^SHA256://')"
[[ "$actual_fingerprint" == "$expected_fingerprint" ]] || {
  echo 'A chave SSH obtida não confere com a API oficial do GitHub.' >&2
  exit 1
}
install -d -o "$APP_USER" -g "$APP_USER" -m 0700 "/home/$APP_USER/.ssh"
touch "/home/$APP_USER/.ssh/known_hosts"
chown "$APP_USER:$APP_USER" "/home/$APP_USER/.ssh/known_hosts"
chmod 0600 "/home/$APP_USER/.ssh/known_hosts"
if ! ssh-keygen -F github.com -f "/home/$APP_USER/.ssh/known_hosts" >/dev/null; then
  printf '%s\n' "$host_key" >> "/home/$APP_USER/.ssh/known_hosts"
fi

if [[ ! -f "$APP_ROOT/prod.git/HEAD" ]]; then
  runuser -u "$APP_USER" -- git init --bare "$APP_ROOT/prod.git"
fi
runuser -u "$APP_USER" -- git --git-dir="$APP_ROOT/prod.git" remote remove origin 2>/dev/null || true
runuser -u "$APP_USER" -- git --git-dir="$APP_ROOT/prod.git" remote add origin "$DEPLOY_REPOSITORY"
runuser -u "$APP_USER" -- git --git-dir="$APP_ROOT/prod.git" config \
  remote.origin.fetch '+refs/heads/prod:refs/remotes/origin/prod'

if [[ -e "$APP_ROOT/.prod-deployed-sha" ]]; then
  [[ "$(tr -d '[:space:]' < "$APP_ROOT/.prod-deployed-sha")" == "$BOOTSTRAP_SHA" ]] || {
    echo 'Marcador de produção já existe e não é o bootstrap esperado; instalação cancelada.' >&2
    exit 1
  }
else
  install -o "$APP_USER" -g "$APP_USER" -m 0640 /dev/null "$APP_ROOT/.prod-deployed-sha"
  printf '%s\n' "$BOOTSTRAP_SHA" > "$APP_ROOT/.prod-deployed-sha"
fi
chown "$APP_USER:$APP_USER" "$APP_ROOT/.prod-deployed-sha"

install -d -o root -g root -m 0755 /usr/local/lib/zokyo
install -o root -g root -m 0755 "$SCRIPT_DIR/pull-prod.sh" /usr/local/lib/zokyo/pull-prod.sh
install -o root -g root -m 0644 "$SCRIPT_DIR/zokyo-pull-prod.service" /etc/systemd/system/zokyo-pull-prod.service
install -o root -g root -m 0644 "$SCRIPT_DIR/zokyo-pull-prod.timer" /etc/systemd/system/zokyo-pull-prod.timer

systemctl_path="$(command -v systemctl)"
sudoers_tmp="/etc/sudoers.d/.zokyo-prod-deploy.$$"
printf '%s ALL=(root) NOPASSWD: %s start zokyo-backup-database.service, %s restart zokyo.service\n' \
  "$APP_USER" "$systemctl_path" "$systemctl_path" > "$sudoers_tmp"
chmod 0440 "$sudoers_tmp"
visudo -cf "$sudoers_tmp"
mv -f -- "$sudoers_tmp" /etc/sudoers.d/zokyo-prod-deploy

systemctl daemon-reload
systemctl disable --now zokyo-pull-prod.timer >/dev/null 2>&1 || true
printf 'CHAVE_PUBLICA_GITHUB_DEPLOY_KEY (somente leitura):\n'
cat "/home/$APP_USER/.ssh/zokyo-prod-readonly.pub"
printf '\nTimer instalado e DESATIVADO. Adicione a chave como deploy key read-only no GitHub, valide o fetch/no-op e só então habilite zokyo-pull-prod.timer.\n'
