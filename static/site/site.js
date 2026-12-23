// Opens and closes the menu on small screens.
document.addEventListener('DOMContentLoaded', () => {
    const button = document.querySelector('.mobile-menu-btn');
    const menu = document.querySelector('.mobile-nav');
    button.addEventListener('click', () => {
        const open = menu.classList.toggle('active');
        button.setAttribute('aria-expanded', open);
    });
});
