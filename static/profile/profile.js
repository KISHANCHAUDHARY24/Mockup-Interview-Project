function getCookie(name) {
    let cookieValue = null;
    if (document.cookie && document.cookie !== '') {
        const cookies = document.cookie.split(';');
        for (let i = 0; i < cookies.length; i++) {
            const cookie = cookies[i].trim();
            if (cookie.substring(0, name.length + 1) === (name + '=')) {
                cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                break;
            }
        }
    }
    return cookieValue;
}

function escapeHtml(value) {
    const div = document.createElement('div');
    div.textContent = value == null ? '' : String(value);
    return div.innerHTML;
}

function showNotification(message, isError = false) {
    const notification = document.createElement('div');
    notification.className = `notification ${isError ? 'error' : ''} visible`;
    const span = document.createElement('span');
    span.textContent = message;
    notification.appendChild(span);
    document.body.appendChild(notification);
    setTimeout(() => {
        notification.classList.remove('visible');
        setTimeout(() => notification.remove(), 300);
    }, 3000);
}

function gradeFor(score) {
    if (score >= 80) return { label: 'Excellent', cls: 'grade-excellent' };
    if (score >= 70) return { label: 'Good', cls: 'grade-good' };
    if (score >= 60) return { label: 'Average', cls: 'grade-average' };
    return { label: 'Poor', cls: 'grade-poor' };
}

document.addEventListener('DOMContentLoaded', () => {
    const csrftoken = getCookie('csrftoken');
    const currentYear = document.getElementById('current-year');
    if (currentYear) currentYear.textContent = new Date().getFullYear();

    // Sidebar tab switching
    document.querySelectorAll('.sidebar-nav .nav-item').forEach(item => {
        item.addEventListener('click', function (e) {
            e.preventDefault();
            document.querySelectorAll('.sidebar-nav .nav-item').forEach(i => i.classList.remove('active'));
            this.classList.add('active');
            document.querySelectorAll('.tab-content').forEach(tab => tab.classList.remove('active'));
            const tabContent = document.getElementById(this.getAttribute('data-tab') + '-tab');
            if (tabContent) tabContent.classList.add('active');
        });
    });

    // Mobile menu toggle
    const mobileMenuBtn = document.querySelector('.mobile-menu-btn');
    const mobileNav = document.querySelector('.mobile-nav');
    if (mobileMenuBtn && mobileNav) {
        mobileMenuBtn.addEventListener('click', () => {
            const isExpanded = mobileMenuBtn.getAttribute('aria-expanded') === 'true';
            mobileMenuBtn.setAttribute('aria-expanded', String(!isExpanded));
            mobileNav.classList.toggle('active');
        });
    }

    // Profile photo upload
    const changePhotoBtn = document.getElementById('changePhotoBtn');
    const profilePictureUpload = document.getElementById('profilePictureUpload');
    const profileAvatar = document.getElementById('profileAvatar');
    if (changePhotoBtn && profilePictureUpload && profileAvatar) {
        changePhotoBtn.addEventListener('click', () => profilePictureUpload.click());
        profilePictureUpload.addEventListener('change', async (e) => {
            const file = e.target.files[0];
            if (!file) return;
            if (file.size > 5 * 1024 * 1024) {
                showNotification('Profile picture must be smaller than 5 MB.', true);
                return;
            }
            const formData = new FormData();
            formData.append('profile_picture', file);
            try {
                const response = await fetch('/profile/', {
                    method: 'POST',
                    headers: { 'X-CSRFToken': csrftoken, 'X-Requested-With': 'XMLHttpRequest' },
                    body: formData
                });
                const data = await response.json();
                if (response.ok) {
                    profileAvatar.src = data.profile_picture || URL.createObjectURL(file);
                    showNotification('Profile picture updated successfully!');
                } else {
                    showNotification(data.error || 'Failed to update profile picture.', true);
                }
            } catch (error) {
                console.error('Error:', error);
                showNotification('Server error, please try again later.', true);
            }
        });
    }

    // Profile form save
    const fieldIds = { full_name: 'firstName', email: 'email', phone: 'phone', location: 'location',
                       profession: 'profession', experience: 'experience', bio: 'bio' };
    const profileForm = document.getElementById('profileForm');
    if (profileForm) {
        profileForm.addEventListener('submit', async (e) => {
            e.preventDefault();
            profileForm.querySelectorAll('.error-message').forEach(el => el.remove());
            const value = id => document.getElementById(id).value.trim();
            const fullName = `${value('firstName')} ${value('lastName')}`.trim();
            const formData = new FormData();
            formData.append('full_name', fullName);
            formData.append('email', value('email'));
            formData.append('phone', value('phone'));
            formData.append('location', value('location'));
            formData.append('profession', value('profession'));
            formData.append('experience', document.getElementById('experience').value);
            formData.append('bio', value('bio'));

            try {
                const response = await fetch('/profile/', {
                    method: 'POST',
                    headers: { 'X-CSRFToken': csrftoken, 'X-Requested-With': 'XMLHttpRequest' },
                    body: formData
                });
                const data = await response.json();
                if (response.ok) {
                    document.getElementById('profileDisplayName').textContent = fullName;
                    document.getElementById('profileDisplayRole').textContent = value('profession');
                    showNotification('Profile updated successfully!');
                } else {
                    Object.keys(data).forEach(field => {
                        const input = document.getElementById(fieldIds[field] || field);
                        if (input && Array.isArray(data[field])) {
                            const errorSpan = document.createElement('span');
                            errorSpan.className = 'error-message';
                            errorSpan.textContent = data[field][0];
                            input.parentElement.appendChild(errorSpan);
                        }
                    });
                    showNotification('Please correct the errors in the form.', true);
                }
            } catch (error) {
                console.error('Error:', error);
                showNotification('Server error, please try again later.', true);
            }
        });

        const btnCancel = profileForm.querySelector('.btn-cancel');
        if (btnCancel) {
            btnCancel.addEventListener('click', () => {
                profileForm.reset();
                profileForm.querySelectorAll('.error-message').forEach(el => el.remove());
                showNotification('Profile changes canceled.');
            });
        }
    }

    // Settings toggles
    async function saveToggle(toggle) {
        toggle.classList.toggle('active');
        const isActive = toggle.classList.contains('active');
        toggle.setAttribute('aria-checked', String(isActive));
        try {
            const response = await fetch('/profile/settings/', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': csrftoken,
                    'X-Requested-With': 'XMLHttpRequest'
                },
                body: JSON.stringify({ [toggle.getAttribute('data-setting')]: isActive })
            });
            if (!response.ok) throw new Error(`HTTP ${response.status}`);
        } catch (error) {
            console.error('Error:', error);
            toggle.classList.toggle('active');
            toggle.setAttribute('aria-checked', String(!isActive));
            showNotification('Failed to update setting.', true);
        }
    }
    document.querySelectorAll('.toggle').forEach(toggle => {
        toggle.setAttribute('aria-checked', String(toggle.classList.contains('active')));
        toggle.addEventListener('click', () => saveToggle(toggle));
        toggle.addEventListener('keydown', (e) => {
            if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                saveToggle(toggle);
            }
        });
    });

    // Interview history (rendered from json_script, escaped)
    const sessionsElement = document.getElementById('sessions-data');
    const sessions = sessionsElement ? JSON.parse(sessionsElement.textContent) : [];
    const scoresList = document.getElementById('scoresList');
    if (scoresList && sessions.length) {
        scoresList.innerHTML = '';
        sessions.forEach(s => {
            const grade = gradeFor(s.overall_score);
            const div = document.createElement('div');
            div.className = 'score-item';
            const coding = s.coding.map(c => `
                <details class="score-coding">
                    <summary>Coding: ${escapeHtml(c.title)} · ${escapeHtml(c.language)} · ${c.passed === null ? 'tests not run' : `${Number(c.passed)} of ${Number(c.total)} tests passed`}</summary>
                    <p>${escapeHtml(c.description)}</p>
                    <p>Score: ${c.score === null ? 'not graded' : `${Number(c.score).toFixed(1)}%`}${c.review_score === null ? '' : ` · Review: ${Number(c.review_score)}%`}${c.complexity.time ? ` · Time: ${escapeHtml(c.complexity.time)}` : ''}${c.complexity.space ? ` · Space: ${escapeHtml(c.complexity.space)}` : ''}</p>
                    <pre>${escapeHtml(c.code || 'No code was written')}</pre>
                </details>`).join('');
            div.innerHTML = `
                <div class="score-info">
                    <div class="score-type">${escapeHtml(s.interview_type)} (${escapeHtml(s.length)})${s.job_role ? ' · ' + escapeHtml(s.job_role) : ''}</div>
                    <div class="score-meta">${escapeHtml(s.date)}</div>
                    ${s.verdict_label ? `<span class="verdict-badge verdict-${escapeHtml(s.verdict)}">${escapeHtml(s.verdict_label)}</span>` : ''}
                </div>
                <div class="score-result">
                    <div class="score-value">${Number(s.overall_score).toFixed(1)}%</div>
                    <div class="score-grade ${grade.cls}">${grade.label}</div>
                </div>
                ${coding}`;
            scoresList.appendChild(div);
        });

        // Progress: latest interview compared with the oldest one shown
        if (sessions.length >= 2) {
            const latest = sessions[0].overall_score;
            const first = sessions[sessions.length - 1].overall_score;
            const change = Math.round(latest - first);
            document.getElementById('progressValue').textContent =
                `${change >= 0 ? '+' : ''}${change} points since your first interview`;
        } else {
            document.getElementById('progressValue').textContent = 'Complete another interview to see progress';
        }
        document.getElementById('progressFill').style.width = `${Math.max(0, Math.min(100, sessions[0].overall_score))}%`;

        // Trend chart (oldest -> newest)
        const canvas = document.getElementById('trendChart');
        if (canvas && window.Chart) {
            const ordered = sessions.slice(0, 20).reverse();
            new Chart(canvas.getContext('2d'), {
                type: 'line',
                data: {
                    labels: ordered.map(s => s.date),
                    datasets: [{ label: 'Overall score', data: ordered.map(s => s.overall_score),
                                 borderColor: '#b4451f', backgroundColor: 'rgba(180, 69, 31,0.12)', fill: true, tension: 0.3 }]
                },
                options: { maintainAspectRatio: false, plugins: { legend: { display: false } },
                           scales: { y: { beginAtZero: true, max: 100 } } }
            });
        }
    }

    // Action buttons
    const links = { helpCenterBtn: '/faq/', contactSupportBtn: '/contact/' };
    Object.entries(links).forEach(([id, url]) => {
        const btn = document.getElementById(id);
        if (btn) btn.addEventListener('click', (e) => { e.preventDefault(); window.location.href = url; });
    });

    // Delete account
    const deleteDialog = document.getElementById('deleteDialog');
    const deleteForm = document.getElementById('deleteForm');
    const deleteError = document.getElementById('deleteError');
    const deleteSubmit = document.getElementById('deleteSubmit');
    document.getElementById('deleteAccountBtn').addEventListener('click', () => {
        deleteForm.reset();
        deleteError.textContent = '';
        deleteDialog.showModal();
    });
    document.getElementById('deleteCancel').addEventListener('click', () => deleteDialog.close());
    deleteForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        deleteError.textContent = '';
        deleteSubmit.disabled = true;
        try {
            const response = await fetch(deleteForm.action, {
                method: 'POST',
                headers: { 'X-CSRFToken': csrftoken, 'X-Requested-With': 'XMLHttpRequest' },
                body: new FormData(deleteForm)
            });
            const data = await response.json();
            if (response.ok) {
                window.location.href = data.redirect;
                return;
            }
            deleteError.textContent = data.error || 'Your account could not be deleted. Please try again.';
        } catch (error) {
            console.error('Error:', error);
            deleteError.textContent = 'Server error, please try again later.';
        }
        deleteSubmit.disabled = false;
    });

    const logoutBtn2 = document.getElementById('logoutBtn2');
    if (logoutBtn2) {
        logoutBtn2.addEventListener('click', async (e) => {
            e.preventDefault();
            try {
                const response = await fetch('/logout/', {
                    method: 'POST',
                    headers: { 'X-CSRFToken': csrftoken, 'X-Requested-With': 'XMLHttpRequest' }
                });
                if (response.ok) {
                    showNotification('Logged out successfully!');
                    setTimeout(() => { window.location.href = '/landing/'; }, 1000);
                } else {
                    showNotification('Failed to log out.', true);
                }
            } catch (error) {
                console.error('Error:', error);
                showNotification('Server error, please try again later.', true);
            }
        });
    }
});
