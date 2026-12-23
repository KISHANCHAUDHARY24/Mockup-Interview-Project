// The site's one popup message, used on every page: a cross to close it, and it closes itself after 5 seconds.
// Use: showPopup('Saved') or showPopup('Could not save', true). It returns a function that closes the popup.
// Messages from Django are already in the page (templates/site/popups.html) and are started below.
(() => {
    const SHOW_FOR = 5000;      // milliseconds
    const box = document.getElementById('popups');

    function start(popup) {
        let timer;
        const close = () => {
            clearTimeout(timer);
            popup.remove();
        };
        const wait = () => {
            clearTimeout(timer);
            timer = setTimeout(close, SHOW_FOR);
        };
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'popup-close';
        button.setAttribute('aria-label', 'Close message');
        button.textContent = '×';
        button.addEventListener('click', close);
        popup.append(button);
        // It stays while someone points at it or reaches it with the keyboard.
        popup.addEventListener('pointerenter', event => { if (event.pointerType === 'mouse') clearTimeout(timer); });
        popup.addEventListener('pointerleave', wait);
        popup.addEventListener('focusin', () => clearTimeout(timer));
        popup.addEventListener('focusout', wait);
        wait();
        return close;
    }

    window.showPopup = (message, isError = false) => {
        // The same message again replaces the old one instead of piling up.
        [...box.children].filter(old => old.firstElementChild.textContent === message).forEach(old => old.remove());
        const popup = document.createElement('div');
        popup.className = isError ? 'popup error' : 'popup';
        popup.setAttribute('role', 'alert');
        const text = document.createElement('p');
        text.textContent = message;
        popup.append(text);
        box.append(popup);
        return start(popup);
    };

    [...box.children].forEach(start);
})();
