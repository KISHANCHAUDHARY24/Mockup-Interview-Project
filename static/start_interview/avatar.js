// The interviewer: two original SVG portraits, drawn in the same style and moved by a few rules.
// Blinking and swaying are CSS animations; this file picks the portrait, the state and the mouth shape.
const Avatar = (() => {
    const MOUTHS = {
        smile: 'M176 246 Q200 262 224 246 Q200 254 176 246 Z',
        small: 'M182 246 Q200 243 218 246 Q200 260 182 246 Z',
        round: 'M188 247 Q200 238 212 247 Q213 264 200 266 Q187 264 188 247 Z',
        wide: 'M176 245 Q200 241 224 245 Q216 270 200 270 Q184 270 176 245 Z',
    };
    const TALKING = ['small', 'wide', 'round', 'small', 'round', 'wide'];

    // Parts both portraits share. `c` holds the colours.
    const eyes = c => `
        <g class="avatar-eyes">
            <ellipse cx="170" cy="196" rx="13" ry="8.5" fill="#fff"/><ellipse cx="230" cy="196" rx="13" ry="8.5" fill="#fff"/>
            <g class="avatar-pupils">
                <circle cx="170" cy="196" r="7" fill="${c.iris}"/><circle cx="230" cy="196" r="7" fill="${c.iris}"/>
                <circle cx="172.5" cy="193.5" r="2" fill="#fff"/><circle cx="232.5" cy="193.5" r="2" fill="#fff"/>
            </g>
            ${c.lashes || ''}
        </g>`;
    const nose = c => `<path d="M200 198 Q194 220 193 224 Q200 231 208 224" fill="none" stroke="${c.shade}" stroke-width="3" stroke-linecap="round"/>`;
    const mouth = c => `<path class="avatar-mouth" d="${MOUTHS.smile}" fill="${c.mouth}" stroke="${c.lip}" stroke-width="3.5" stroke-linejoin="round"/>`;

    const priya = () => {
        const c = { iris: '#4a2c1d', shade: '#a9683f', mouth: '#6d1f2b', lip: '#b4474f',
                    lashes: '<path d="M155 193 Q168 182 184 192 M216 192 Q232 182 245 193" fill="none" stroke="#241812" stroke-width="3.5" stroke-linecap="round"/>' };
        return `
        <g class="avatar-body">
            <path d="M126 190 Q112 92 200 86 Q288 92 274 190 Q272 262 298 330 Q250 356 200 350 Q150 356 102 330 Q128 262 126 190 Z" fill="#2a1a15"/>
            <path d="M56 420 Q60 334 144 316 L200 306 L256 316 Q340 334 344 420 Z" fill="#0f6b6b"/>
            <path d="M166 304 L200 366 L234 304 Z" fill="#fdf6ec"/>
            <path d="M174 262 L174 306 Q200 344 226 306 L226 262 Z" fill="#b9774b"/>
            <path d="M160 308 L200 390 L140 420 L112 326 Z M240 308 L200 390 L260 420 L288 326 Z" fill="#0b5555"/>
            <g class="avatar-head">
                <ellipse cx="139" cy="206" rx="9" ry="15" fill="#c98658"/><ellipse cx="261" cy="206" rx="9" ry="15" fill="#c98658"/>
                <circle cx="138" cy="225" r="4.5" fill="#e8b84a"/><circle cx="262" cy="225" r="4.5" fill="#e8b84a"/>
                <path d="M140 180 Q140 118 200 116 Q260 118 260 180 Q262 236 232 268 Q200 294 168 268 Q138 236 140 180 Z" fill="#cf8e60"/>
                <circle cx="160" cy="228" r="11" fill="#d9775f" opacity="0.3"/><circle cx="240" cy="228" r="11" fill="#d9775f" opacity="0.3"/>
                <path d="M132 208 Q124 104 206 100 Q280 106 268 208 Q262 160 222 134 Q176 148 146 164 Q134 180 132 208 Z" fill="#35211a"/>
                <g class="avatar-brows" fill="none" stroke="#2a1a15" stroke-width="4.5" stroke-linecap="round">
                    <path d="M154 176 Q169 168 185 175"/><path d="M215 175 Q231 168 246 176"/>
                </g>
                ${eyes(c)}${nose(c)}${mouth(c)}
            </g>
        </g>`;
    };

    const aarav = () => {
        const c = { iris: '#3a2519', shade: '#9a6240', mouth: '#5f1f22', lip: '#a35a4c' };
        return `
        <g class="avatar-body">
            <path d="M40 420 Q46 330 140 314 L200 306 L260 314 Q354 330 360 420 Z" fill="#27406b"/>
            <path d="M160 306 L200 372 L240 306 Z" fill="#f4f7fb"/>
            <path d="M172 262 L172 306 Q200 336 228 306 L228 262 Z" fill="#a66c46"/>
            <path d="M192 346 L208 346 L216 420 L184 420 Z" fill="#8f2f3c"/><path d="M188 334 L212 334 L207 350 L193 350 Z" fill="#a83a48"/>
            <path d="M156 306 L190 400 L150 420 L104 324 Z M244 306 L210 400 L250 420 L296 324 Z" fill="#1c3054"/>
            <g class="avatar-head">
                <ellipse cx="134" cy="204" rx="11" ry="17" fill="#b87c53"/><ellipse cx="266" cy="204" rx="11" ry="17" fill="#b87c53"/>
                <path d="M136 176 Q136 116 200 114 Q264 116 264 176 L262 226 Q256 262 226 280 Q200 292 174 280 Q144 262 138 226 Z" fill="#c1865b"/>
                <path d="M138 214 Q146 236 170 236 Q200 226 230 236 Q254 236 262 214 L262 228 Q256 262 226 280 Q200 292 174 280 Q144 262 138 228 Z" fill="#3a2a22" opacity="0.26"/>
                <path d="M132 188 Q122 100 184 88 Q258 78 270 130 Q274 160 268 188 Q264 164 254 150 Q214 154 176 138 Q150 146 146 164 Q138 172 132 188 Z" fill="#1d1614"/>
                <g class="avatar-brows" fill="none" stroke="#1d1614" stroke-width="6.5" stroke-linecap="round">
                    <path d="M153 175 L185 173"/><path d="M215 173 L247 175"/>
                </g>
                ${eyes(c)}
                <g fill="none" stroke="#2b3442" stroke-width="3.5">
                    <rect x="149" y="181" width="42" height="32" rx="11"/><rect x="209" y="181" width="42" height="32" rx="11"/>
                    <path d="M191 194 Q200 189 209 194 M149 192 L137 189 M251 192 L263 189"/>
                </g>
                ${nose(c)}${mouth(c)}
            </g>
        </g>`;
    };

    const PORTRAITS = { priya, aarav };
    const STATUS = { idle: 'is ready', speaking: 'is speaking', listening: 'is listening', thinking: 'is thinking' };
    const still = window.matchMedia('(prefers-reduced-motion: reduce)');
    let name = 'Interviewer';
    let mouthPath = null;
    let loop = null;
    let step = 0;

    function shape(key) {
        if (mouthPath) mouthPath.setAttribute('d', MOUTHS[key]);
    }

    function nextShape() {
        step = (step + 1) % TALKING.length;
        shape(TALKING[step]);
    }

    function draw(interviewer) {
        name = interviewer.name;
        const holder = document.getElementById('avatar');
        const portrait = PORTRAITS[interviewer.key] || priya;
        // Fixed drawings from this file only: no question, answer or name goes into this HTML.
        holder.innerHTML = `<svg viewBox="0 74 400 336" preserveAspectRatio="xMidYMax meet" aria-hidden="true">${portrait()}</svg>`;
        holder.setAttribute('aria-label', `${name}, your interviewer`);
        document.getElementById('interviewer-name').textContent = name;
        mouthPath = holder.querySelector('.avatar-mouth');
    }

    function setState(state) {
        document.getElementById('interviewer-tile').dataset.state = state;
        const status = document.getElementById('interviewer-status');
        const text = `${name} ${STATUS[state]}`;
        if (status.textContent !== text) status.textContent = text;
        clearInterval(loop);
        loop = null;
        shape('smile');
        if (state === 'speaking' && !still.matches) loop = setInterval(nextShape, 140);
    }

    // Called at each spoken word: moves the mouth in time with the voice when the browser reports words.
    function word() {
        if (loop) nextShape();
    }

    return { draw, setState, word };
})();
