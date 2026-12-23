// Shared by login, signup and the password pages: every eye button shows or hides its own field.
document.querySelectorAll('.toggle-password').forEach(button => {
    const input = button.parentElement.querySelector('input');
    button.addEventListener('click', () => {
        const show = input.type === 'password';
        input.type = show ? 'text' : 'password';
        button.setAttribute('aria-pressed', show);
        button.title = show ? 'Hide password' : 'Show password';
    });
});
