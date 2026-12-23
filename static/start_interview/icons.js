// Icon buttons: swaps the picture and the words for it. The label is the tooltip and what screen readers say.
function setIconButton(id, icon, label) {
    const button = document.getElementById(id);
    button.querySelector('use').setAttribute('href', `#icon-${icon}`);
    button.setAttribute('aria-label', label);
    button.title = label;
}
