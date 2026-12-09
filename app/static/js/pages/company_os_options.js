document.querySelectorAll('[data-company-os-options]').forEach(form => {
  form.addEventListener('click', event => {
    const remove = event.target.closest('[data-option-remove]');
    if (remove) {
      remove.closest('.option-row').remove();
      return;
    }
    const add = event.target.closest('[data-option-add]');
    if (!add) return;
    const group = add.dataset.optionAdd;
    const row = form.querySelector('template').content.cloneNode(true);
    row.querySelector('[type="hidden"]').name = group + '_key[]';
    const label = row.querySelector('[type="text"]');
    label.name = group + '_label[]';
    form.querySelector(`[data-options-list="${group}"]`).append(row);
    label.focus();
  });
});
