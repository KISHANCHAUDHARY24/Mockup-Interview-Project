// Feedback page. `report` and `questionRounds` come from the server as JSON (see feedback.html).
// All AI and candidate text goes in through textContent, never as HTML.

const CRITERIA = [['clarity', 'Clarity'], ['relevance', 'Relevance'], ['confidence', 'Confidence'],
                  ['conciseness', 'Conciseness'], ['problem_solving', 'Problem-Solving']];
const STAR_PARTS = [['situation', 'Situation'], ['task', 'Task'], ['action', 'Action'], ['result', 'Result']];
const STAR_MARKS = { clear: '✓', partial: '~', missing: '✗' };
const NOT_GRADED = 'Could not be graded';
const DISCLAIMER = 'Practice result from AI, not a real hiring decision.';

function toggleMenu() {
    const isExpanded = document.querySelector('.mobile-nav').classList.toggle('active');
    document.querySelector('.mobile-menu-btn').setAttribute('aria-expanded', isExpanded);
}

function showTab(tabId) {
    document.querySelectorAll('.content').forEach(content => {
        content.style.display = content.id === tabId ? 'block' : 'none';
    });
    document.querySelectorAll('.tab').forEach(tab => {
        tab.classList.toggle('active', tab.dataset.tab === tabId);
    });
}

function toggleBreakdown() {
    const isExpanded = document.getElementById('performance-breakdown').classList.toggle('visible');
    document.querySelector('.toggle-breakdown').setAttribute('aria-expanded', isExpanded);
    document.querySelector('.toggle-breakdown').textContent = isExpanded ? 'Hide Details' : 'View Details';
}

// Create an element with a class and plain text, and append any children.
function el(tag, className, text, children) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    (children || []).forEach(child => { if (child) node.appendChild(child); });
    return node;
}

function scoreText(score) {
    return score === null || score === undefined ? NOT_GRADED : `${score}%`;
}

function scoreColor(score) {
    if (score >= 85) return '#16a34a';
    if (score >= 70) return '#b4451f';
    if (score >= 40) return '#d97706';
    return '#dc2626';
}

function bar(percent) {
    const fill = el('div', 'progress');
    fill.style.width = `${Math.max(0, Math.min(100, percent))}%`;
    fill.style.background = scoreColor(percent);
    const track = el('div', 'progress-bar', null, [fill]);
    track.setAttribute('aria-hidden', 'true');   // the number next to it says the same
    return track;
}

function setCircle(fillId, textId, score) {
    document.getElementById(textId).textContent = report.has_scores ? `${score}%` : '–';
    const circle = document.getElementById(fillId);
    circle.setAttribute('stroke-dasharray', `${report.has_scores ? score : 0}, 100`);
    circle.style.stroke = scoreColor(score);
}

function fillList(id, items, emptyText) {
    const list = document.getElementById(id);
    (items.length ? items : [emptyText]).forEach(item => list.appendChild(el('li', '', item)));
}

function roundStatus(round) {
    if (round.score !== null) return `${round.score}%`;
    return round.reached ? NOT_GRADED : 'Not reached';
}

function renderOverview() {
    const badge = document.getElementById('verdict-badge');
    badge.textContent = report.verdict_label;
    badge.classList.add(`verdict-${report.verdict}`);
    document.getElementById('committee-summary').textContent = report.summary.text;
    document.getElementById('verdict-reason').textContent =
        report.summary.source === 'ai' ? report.verdict_reason : '';   // the simple summary already includes it
    setCircle('score-circle-fill', 'score-text', report.overall_score);

    const rounds = document.getElementById('round-scores');
    report.rounds.forEach(round => {
        const note = round.assessed ? '' : ' (not part of the verdict)';
        rounds.appendChild(el('div', 'score-row', null, [
            el('div', 'score-row-head', null, [el('span', '', round.name + note), el('strong', '', roundStatus(round))]),
            round.score !== null ? bar(round.score) : null,
        ]));
    });

    const skills = document.getElementById('skill-scores');
    if (!report.skills.length) skills.appendChild(el('p', 'muted', 'No skills were rated in this interview.'));
    report.skills.forEach(skill => {
        skills.appendChild(el('div', 'score-row', null, [
            el('div', 'score-row-head', null, [el('span', 'skill-name', skill.name), el('strong', '', `${skill.score}/10`)]),
            bar(skill.score * 10),
        ]));
    });

    fillList('strengths-list', report.summary.strengths, 'No clear strengths were found in the answers.');
    fillList('improvements-list', report.summary.improvements, 'No improvements were suggested.');
    fillList('practice-plan', report.summary.practice_plan, 'Complete another interview to get a plan.');

    const breakdown = document.getElementById('breakdown-list');
    CRITERIA.forEach(([key, label]) => {
        breakdown.appendChild(el('li', '', null,
            [el('span', '', `${label}:`), el('span', '', `${(report.breakdown[key] || 0).toFixed(1)}/10`)]));
    });
}

function labelled(label, text, className) {
    const p = el('p', className);
    p.appendChild(el('span', 'field-label', `${label}: `));
    p.appendChild(document.createTextNode(text));
    return p;
}

function hintText(answer) {
    return `Hint used (-${answer.hint_penalty})`;
}

function testsText(coding) {
    return coding.passed === null ? 'Not run, so the score comes from the review only'
        : `${coding.passed} of ${coding.total} passed`;
}

// The lines about a coding answer, as [label, text], for the page and the PDF.
function codingFacts(coding) {
    const { time, space } = coding.complexity;
    return [
        ['Language', coding.language],
        ['Tests', testsText(coding)],
        ['Code review', coding.review_score === null ? 'Not available, so there is no review in the score' : `${coding.review_score}%`],
        ...(time ? [['Time complexity', time]] : []),
        ...(space ? [['Space complexity', space]] : []),
    ];
}

function answerBody(answer) {
    const { coding } = answer;
    const nodes = coding ? [
        ...coding.description.split('\n\n').map(text => el('p', 'muted', text)),
        ...codingFacts(coding).map(([label, text]) => labelled(label, text)),
        el('p', 'field-label', 'Your code:'),
        el('pre', 'answer-code', answer.answer || 'No code was written'),
    ] : [labelled('Your answer', answer.answer || (answer.has_audio
        ? 'Audio answer (it could not be turned into text)' : 'No answer given'), 'answer-text')];
    if (answer.hint_penalty) nodes.unshift(el('p', 'hint-used', hintText(answer)));
    if (answer.feedback) nodes.push(labelled('Feedback', answer.feedback));
    if (answer.strengths.length) nodes.push(labelled('Strengths', answer.strengths.join('; ')));
    if (answer.improvements.length) nodes.push(labelled('Areas to improve', answer.improvements.join('; ')));
    if (answer.skills.length) {
        nodes.push(el('ul', 'skill-notes', null, answer.skills.map(skill =>
            el('li', '', `${skill.name}: ${skill.score}/10${skill.reason ? ' – ' + skill.reason : ''}`))));
    }
    return nodes;
}

function starCheck(star) {
    const parts = STAR_PARTS.map(([key, label]) =>
        el('li', `star-part star-${star[key]}`, `${STAR_MARKS[star[key]]} ${label}: ${star[key]}`));
    return el('div', 'star-check', null, [
        el('h4', '', 'STAR check'), el('ul', 'star-parts', null, parts),
        star.tip ? labelled('Tip', star.tip) : null]);
}

const questionText = answer => answer.coding ? `Coding exercise: ${answer.coding.title}` : answer.question;

function renderQuestions() {
    setCircle('avg-score-circle-fill', 'avg-score-text', report.average_score);
    const container = document.getElementById('question-breakdown');
    questionRounds.forEach(round => {
        const section = el('section', 'round-section', null, [el('h3', 'round-title', round.name)]);
        round.questions.forEach(question => {
            const [main, ...followUps] = question.answers;
            const card = el('article', 'question', null, [
                el('div', 'question-head', null, [
                    el('h4', '', `Question ${question.number}`), el('span', 'score', scoreText(question.score))]),
                el('p', 'question-title', questionText(main)),
                followUps.length && main.score !== null
                    ? el('p', 'muted', `Average of this answer (${main.score}%) and its follow-ups.`) : null,
                ...answerBody(main),
            ]);
            followUps.forEach(followUp => {
                card.appendChild(el('div', 'follow-up', null, [
                    el('div', 'question-head', null, [
                        el('h5', '', `Follow-up ${followUp.follow_up_number}`),
                        el('span', 'score', scoreText(followUp.score))]),
                    el('p', 'question-title', followUp.question),
                    ...answerBody(followUp),
                ]));
            });
            if (question.star) card.appendChild(starCheck(question.star));
            section.appendChild(card);
        });
        container.appendChild(section);
    });
}

function initCharts() {
    const primary = getComputedStyle(document.documentElement).getPropertyValue('--primary-color').trim();
    try {
        new Chart(document.getElementById('radarChart').getContext('2d'), {
            type: 'radar',
            data: {
                labels: CRITERIA.map(([, label]) => label),
                datasets: [{ label: 'Performance', data: CRITERIA.map(([key]) => report.breakdown[key] || 0),
                             backgroundColor: 'rgba(180, 69, 31, 0.2)', borderColor: primary, borderWidth: 2 }]
            },
            options: {
                maintainAspectRatio: false,
                plugins: { legend: { display: false } },
                scales: { r: { beginAtZero: true, max: 10, ticks: { stepSize: 2, display: false }, pointLabels: { padding: 2, font: { size: 12 } } } }
            }
        });
    } catch (error) {
        console.error('Radar chart failed:', error);
        document.getElementById('radarChartError').style.display = 'block';
    }
    try {
        const questions = questionRounds.flatMap(round => round.questions);
        new Chart(document.getElementById('barChart').getContext('2d'), {
            type: 'bar',
            data: {
                labels: questions.map(q => `Q${q.number}`),
                datasets: [{ label: 'Question scores', data: questions.map(q => q.score), backgroundColor: primary }]
            },
            options: { scales: { y: { beginAtZero: true, max: 100, ticks: { stepSize: 20 } } } }
        });
    } catch (error) {
        console.error('Bar chart failed:', error);
        document.getElementById('barChartError').style.display = 'block';
    }
}

// jsPDF's built-in fonts only cover Latin-1, so swap common symbols and mark anything else.
function pdfText(text) {
    return String(text).replace(/[‘’]/g, "'").replace(/[“”]/g, '"').replace(/[–—]/g, '-').replace(/…/g, '...')
        .replace(/→/g, '->').replace(/[^\n\x20-\x7E\xA0-\xFF]/g, '?');
}

function buildPDF() {
    const doc = new window.jspdf.jsPDF();
    const left = 15, width = 180, bottom = 282;
    let y = 18;
    // Wraps long text and starts a new page when needed.
    const write = (text, { size = 10, bold = false, indent = 0, gap = 2, font = 'helvetica' } = {}) => {
        doc.setFontSize(size);
        doc.setFont(font, bold ? 'bold' : 'normal');
        const lineHeight = size * 0.45;
        doc.splitTextToSize(pdfText(text), width - indent).forEach(line => {
            if (y > bottom) { doc.addPage(); y = 18; }
            doc.text(line, left + indent, y);
            y += lineHeight;
        });
        y += gap;
    };
    const heading = text => { y += 3; if (y > bottom - 15) { doc.addPage(); y = 18; } write(text, { size: 13, bold: true }); };
    const bullets = items => items.forEach(item => write(`- ${item}`, { indent: 3 }));
    const answer = (a, indent) => {
        if (a.hint_penalty) write(hintText(a), { indent });
        if (a.coding) {
            write(a.coding.description, { indent });
            codingFacts(a.coding).forEach(([label, text]) => write(`${label}: ${text}`, { indent, gap: 1 }));
            write('Your code:', { indent, gap: 1 });
            write((a.answer || 'No code was written').replace(/\t/g, '    '), { size: 9, indent: indent + 3, font: 'courier' });
        } else {
            write(`Your answer: ${a.answer || 'No text available'}`, { indent });
        }
        if (a.feedback) write(`Feedback: ${a.feedback}`, { indent });
        if (a.strengths.length) write(`Strengths: ${a.strengths.join('; ')}`, { indent });
        if (a.improvements.length) write(`Areas to improve: ${a.improvements.join('; ')}`, { indent });
    };

    write('Interview Feedback - InterviewAI', { size: 16, bold: true });
    write(`Interview length: ${report.length}`, { size: 11 });
    write(`Verdict: ${report.verdict_label}`, { size: 13, bold: true });
    write(`Overall score: ${report.has_scores ? report.overall_score + '%' : 'not graded'}`, { size: 11 });
    write(DISCLAIMER, { size: 9 });
    write(report.summary.text);
    if (report.summary.source === 'ai') write(report.verdict_reason);
    heading('Round scores');
    bullets(report.rounds.map(r => `${r.name}: ${roundStatus(r)}`));
    if (report.skills.length) {
        heading('Skill scores');
        bullets(report.skills.map(s => `${s.name}: ${s.score}/10`));
    }
    if (report.cv) {
        const lines = items => items.map(item => `${item.name}: ${item.label}${item.score === null ? '' : ` (${item.score}%)`}`);
        if (report.cv.cv.length) { heading('Your CV in this interview'); bullets(lines(report.cv.cv)); }
        if (report.cv.job.length) { heading('Skills from the job advert'); bullets(lines(report.cv.job)); }
    }
    [['Strengths', 'strengths'], ['Areas for improvement', 'improvements'], ['Practice plan', 'practice_plan']]
        .forEach(([title, key]) => {
            if (report.summary[key].length) { heading(title); bullets(report.summary[key]); }
        });
    questionRounds.forEach(round => {
        heading(round.name);
        round.questions.forEach(question => {
            const [main, ...followUps] = question.answers;
            write(`Question ${question.number} (${scoreText(question.score)}): ${questionText(main)}`, { bold: true });
            answer(main, 3);
            followUps.forEach(f => {
                write(`Follow-up ${f.follow_up_number} (${scoreText(f.score)}): ${f.question}`, { bold: true, indent: 6 });
                answer(f, 9);
            });
            if (question.star) {
                write('STAR check: ' + STAR_PARTS.map(([key, label]) => `${label} ${question.star[key]}`).join(', ')
                    + (question.star.tip ? `. Tip: ${question.star.tip}` : ''), { indent: 3 });
            }
        });
    });
    return doc;
}

document.addEventListener('DOMContentLoaded', () => {
    const backToTop = document.querySelector('.back-to-top');
    window.addEventListener('scroll', () => backToTop.classList.toggle('visible', window.scrollY > 300));
    backToTop.addEventListener('click', () => window.scrollTo({ top: 0, behavior: 'smooth' }));
    document.querySelector('.mobile-menu-btn').addEventListener('click', toggleMenu);
    document.getElementById('current-year').textContent = new Date().getFullYear();

    if (typeof report === 'undefined' || !report) return;   // no interview yet: the page says so

    renderOverview();
    renderQuestions();
    initCharts();
    document.querySelectorAll('.tab').forEach(tab => tab.addEventListener('click', () => showTab(tab.dataset.tab)));
    document.querySelector('.toggle-breakdown').addEventListener('click', toggleBreakdown);
    document.getElementById('download-feedback').addEventListener('click', () => {
        try {
            buildPDF().save('interview_feedback.pdf');
        } catch (error) {
            console.error('PDF download failed:', error);
            showPopup('The PDF could not be created. Check your connection and reload the page.', true);
        }
    });
});
