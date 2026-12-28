/* ==========================================================================
   SHOTLAB v26 — 컨티뉴이티 시트 + 멀티샷 빌더 / 프롬프트 린터·검열 회피 변환기
   - Vanilla JS, 외부 API 없음. localStorage('shotlab_continuity_v1')에 저장.
   - index.html 뒤에 <script defer>로 로드됩니다.
   ========================================================================== */
(function () {
  'use strict';

  var LS_KEY = 'shotlab_continuity_v1';

  function $(sel, root) { return (root || document).querySelector(sel); }
  function $$(sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); }
  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function pad2(n) { return n < 10 ? '0' + n : String(n); }
  function uid() { return 'sh' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6); }

  /* ── Toast / copy (본 사이트와 동일한 동작: clipboard → execCommand 폴백) ── */
  var toastTimer = null;
  function toast(msg) {
    var el = document.getElementById('toast');
    if (!el) return;
    el.textContent = msg;
    el.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.classList.remove('show'); }, 1900);
  }
  function copy(text, label, cb) {
    var str = String(text == null ? '' : text);
    if (!str.trim()) { toast('복사할 내용이 없어요'); return; }
    function done() { toast(label || '복사했어요!'); if (typeof cb === 'function') cb(); }
    function fallback() {
      var ta = document.createElement('textarea');
      ta.value = str;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.top = '-9999px';
      ta.style.left = '-9999px';
      document.body.appendChild(ta);
      ta.focus();
      ta.select();
      var ok = false;
      try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
      document.body.removeChild(ta);
      if (ok) done(); else toast('복사가 막혔어요 — 직접 선택해 복사해 주세요');
    }
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(str).then(done).catch(fallback);
    } else {
      fallback();
    }
  }

  /* ======================================================================
     1. 컨티뉴이티 시트 + 멀티샷 빌더
     ====================================================================== */
  var SHEET_FIELDS = [
    { key: 'character', en: 'Character', label: '캐릭터 (외형·나이·헤어)',
      ph: '예: 마른 체형의 40대 후반 한국인 남성, 짧은 회색 머리, 옅은 수염' },
    { key: 'costume', en: 'Costume', label: '의상 (색상·재질 고정)',
      ph: '예: 베이지색 트렌치코트, 네이비 정장, 검은 넥타이, 가죽 구두' },
    { key: 'prop', en: 'Prop', label: '핵심 소품 (어느 손인지 포함)',
      ph: '예: 오른손에 검은 우산, 왼쪽 주머니에 작은 노트' },
    { key: 'location', en: 'Location', label: '장소·배경 (공간 구조)',
      ph: '예: 비 내리는 좁은 골목, 양쪽 벽돌 벽, 젖은 아스팔트, 왼쪽 바닥에 증기구' },
    { key: 'lighting', en: 'Lighting', label: '조명·시간대 (주광원 방향)',
      ph: '예: 밤, 카메라 왼쪽 네온 간판이 주광원, 젖은 바닥 반사광' },
    { key: 'tone', en: 'Color & Style', label: '색감·스타일 톤',
      ph: '예: 네오 누아르, 청록·마젠타 색감, 아나모픽 렌즈, 필름 그레인' },
    { key: 'gaze', en: 'Gaze & Screen Direction', label: '시선·화면 방향 (좌↔우 180도 규칙)',
      ph: '예: 인물은 화면 오른쪽을 바라보고 왼→오로 이동, 카메라는 늘 인물 오른쪽에서 촬영(180도 라인 유지)' }
  ];

  var ROLES = [
    { key: 'opening', ko: '오프닝', en: 'Opening' },
    { key: 'build', ko: '전개', en: 'Build' },
    { key: 'climax', ko: '클라이맥스', en: 'Climax' },
    { key: 'insert', ko: '인서트', en: 'Insert' },
    { key: 'ending', ko: '엔딩', en: 'Ending' }
  ];
  var SIZES = [
    { key: 'wide', ko: '와이드', en: 'wide shot' },
    { key: 'medium', ko: '미디엄', en: 'medium shot' },
    { key: 'closeup', ko: '클로즈업', en: 'close-up shot' },
    { key: 'ecu', ko: '익스트림 클로즈업', en: 'extreme close-up shot' }
  ];
  function roleOf(k) { return ROLES.filter(function (r) { return r.key === k; })[0] || ROLES[1]; }
  function sizeOf(k) { return SIZES.filter(function (s) { return s.key === k; })[0] || SIZES[1]; }

  var PRESETS = [
    {
      id: 'noir',
      title: '네온 누아르 탐정',
      sheet: {
        character: 'A weathered Korean male detective in his late 40s, lean build, short graying hair, light stubble, tired eyes',
        costume: 'wrinkled beige trench coat over a dark navy suit and black tie, leather shoes',
        prop: 'a black umbrella in his right hand, a small worn notebook in his left coat pocket',
        location: 'a narrow rain-soaked neon alley in Seoul, brick walls on both sides, wet asphalt reflecting signs, steam rising from a floor vent on the left',
        lighting: 'night, pink and cyan neon signs act as the key light from camera-left, wet ground reflections, soft fill from the right',
        tone: 'neo-noir, teal and magenta palette, anamorphic lens, subtle film grain, cinematic contrast',
        gaze: 'he looks camera-right and walks left-to-right; camera stays on his right side of the 180-degree line in every shot'
      },
      shots: [
        { role: 'opening', size: 'wide', duration: 4,
          note: 'Slow dolly in from behind at low eye level, rain falling — he stops under the neon sign and opens the black umbrella with his right hand.' },
        { role: 'build', size: 'medium', duration: 3,
          note: 'Handheld follow from his right side with slight parallax — he glances back over his shoulder toward the alley entrance and tightens his grip on the umbrella handle.' },
        { role: 'climax', size: 'closeup', duration: 3,
          note: 'Slow push-in, shallow depth of field — rain drips from the umbrella edge; his eyes narrow as neon light flickers across his face, looking camera-right.' }
      ]
    },
    {
      id: 'cafe',
      title: '카페 일상 브이로그',
      sheet: {
        character: 'A cheerful Korean woman in her mid-20s, shoulder-length wavy dark brown hair, light natural makeup, warm smile',
        costume: 'oversized cream knit sweater, light blue jeans, small silver necklace',
        prop: 'a white ceramic latte cup in her right hand, a canvas tote bag on her left shoulder',
        location: 'a bright minimalist corner cafe, wooden table beside a large window on the left, plants on the windowsill, soft morning street outside',
        lighting: 'late morning, soft diffused daylight from the window on camera-left, warm bounce fill from the right',
        tone: 'clean lifestyle vlog, warm cream and soft green palette, 35mm lens, natural colors',
        gaze: 'she faces the camera and often looks toward the window on camera-left; camera stays on the window side for every shot'
      },
      shots: [
        { role: 'opening', size: 'wide', duration: 4,
          note: 'Static wide shot from across the table, window light on the left — she sets the white latte cup on the wooden table and sits down, smiling at the camera.' },
        { role: 'build', size: 'closeup', duration: 3,
          note: 'Slow orbit to the right around the cup, shallow depth of field — steam curls from the latte as she lifts the cup with her right hand.' },
        { role: 'ending', size: 'medium', duration: 3,
          note: 'Gentle handheld at eye level — she takes a sip, looks out the window on the left and nods with a small satisfied smile, tote bag hanging on the chair.' }
      ]
    },
    {
      id: 'sageuk',
      title: '사극 액션',
      sheet: {
        character: 'A stern Korean male swordsman in his early 30s, tall athletic build, long black hair tied in a topknot, sharp eyes',
        costume: 'dark indigo hanbok robe with a weathered leather chest strap, cloth leg wraps, worn straw sandals',
        prop: 'a single-edged steel sword in his right hand, a cloth-wrapped scabbard on his left hip',
        location: 'a narrow dirt courtyard between traditional hanok walls, wooden gate at the far end, scattered dry leaves, misty mountain ridge above the roof',
        lighting: 'overcast late afternoon, soft cool key light from camera-right, drifting mist in the background',
        tone: 'historical action drama, desaturated indigo and dusty brown palette, 50mm anamorphic lens, fine grain',
        gaze: 'he faces camera-left toward his opponent; camera stays on his left side of the 180-degree line for every shot'
      },
      shots: [
        { role: 'opening', size: 'wide', duration: 4,
          note: 'Static wide shot, slight low angle — he stands alone in the courtyard, robe moving in the wind, then grips the sword handle with his right hand.' },
        { role: 'build', size: 'medium', duration: 3,
          note: 'Quick handheld push-in from his left side — he draws the blade in one smooth motion and takes a low ready stance, eyes fixed camera-left.' },
        { role: 'climax', size: 'closeup', duration: 3,
          note: 'Slow-motion close-up with shallow focus — a dry leaf slices past the blade while his eyes lock on the target off camera-left.' }
      ]
    }
  ];

  function emptySheet() {
    var s = {};
    SHEET_FIELDS.forEach(function (f) { s[f.key] = ''; });
    return s;
  }
  function emptyState() { return { sheet: emptySheet(), shots: [] }; }
  function normalizeShot(o) {
    o = o || {};
    var d = parseInt(o.duration, 10);
    return {
      id: (typeof o.id === 'string' && o.id) ? o.id : uid(),
      role: ROLES.some(function (r) { return r.key === o.role; }) ? o.role : 'build',
      size: SIZES.some(function (s) { return s.key === o.size; }) ? o.size : 'medium',
      duration: Math.min(10, Math.max(1, isNaN(d) ? 4 : d)),
      note: typeof o.note === 'string' ? o.note : '',
      refImage: typeof o.refImage === 'string' ? o.refImage : '',
      seed: typeof o.seed === 'string' ? o.seed : '',
      passed: !!o.passed
    };
  }
  function normalizeState(raw) {
    var st = emptyState();
    if (raw && typeof raw === 'object') {
      if (raw.sheet && typeof raw.sheet === 'object') {
        SHEET_FIELDS.forEach(function (f) { if (typeof raw.sheet[f.key] === 'string') st.sheet[f.key] = raw.sheet[f.key]; });
      }
      if (Array.isArray(raw.shots)) st.shots = raw.shots.map(normalizeShot);
    }
    return st;
  }
  function stateFromPreset(p) {
    return normalizeState({ sheet: p.sheet, shots: p.shots });
  }

  var state = emptyState();
  var hasSaved = false;
  try {
    var rawSaved = localStorage.getItem(LS_KEY);
    if (rawSaved) { state = normalizeState(JSON.parse(rawSaved)); hasSaved = true; }
  } catch (e) { hasSaved = false; }
  if (!hasSaved) state = stateFromPreset(PRESETS[0]); // 첫 방문: 빈 화면 대신 예시 프리셋으로 시작

  function save() { try { localStorage.setItem(LS_KEY, JSON.stringify(state)); } catch (e) {} }

  function buildFixedBlock() {
    var lines = [];
    SHEET_FIELDS.forEach(function (f) {
      var v = (state.sheet[f.key] || '').trim();
      if (v) lines.push('- ' + f.en + ': ' + v);
    });
    if (!lines.length) return '';
    return '[FIXED] CONTINUITY SHEET — keep identical in every shot\n' + lines.join('\n');
  }
  function shotHeader(shot, idx, total) {
    var r = roleOf(shot.role), s = sizeOf(shot.size);
    return '[SHOT ' + pad2(idx + 1) + (total ? '/' + pad2(total) : '') + ' · ' + r.en.toUpperCase() + ' · ' + s.en.toUpperCase() + ' · ' + shot.duration + 's]';
  }
  function shotBlock(shot, idx, total) {
    var lines = [shotHeader(shot, idx, total)];
    var note = (shot.note || '').trim();
    if (note) lines.push('Camera / Action: ' + note);
    return lines.join('\n');
  }
  function buildShotPrompt(shot, idx, total) {
    var parts = [];
    var fixed = buildFixedBlock();
    if (fixed) parts.push(fixed);
    parts.push(shotBlock(shot, idx, total || 0));
    return parts.join('\n\n');
  }
  function buildFullScript() {
    var n = state.shots.length;
    var out = ['SHOTLAB MULTI-SHOT SCRIPT · ' + n + ' SHOT' + (n === 1 ? '' : 'S') + (n ? ' · total ' + state.shots.reduce(function (a, s) { return a + (parseInt(s.duration, 10) || 0); }, 0) + 's' : '')];
    var fixed = buildFixedBlock();
    if (fixed) out.push(fixed);
    state.shots.forEach(function (shot, i) {
      var r = roleOf(shot.role), s = sizeOf(shot.size);
      var head = '--- SHOT ' + pad2(i + 1) + '/' + pad2(n) + ' · ' + r.ko + ' (' + r.en.toUpperCase() + ') · ' + s.ko + ' (' + s.en.toUpperCase() + ') · ' + shot.duration + 's ---';
      var body = (shot.note || '').trim() || '(카메라/동작 메모 없음)';
      var rec = [];
      if ((shot.refImage || '').trim()) rec.push('참조 이미지: ' + shot.refImage.trim());
      if ((shot.seed || '').trim()) rec.push('시드/모델: ' + shot.seed.trim());
      rec.push(shot.passed ? '통과 ✓' : '미통과');
      out.push(head + '\n' + body + '\n[' + rec.join(' | ') + ']');
    });
    return out.join('\n\n');
  }

  function computeGuards(shots) {
    var badges = shots.map(function () { return []; });
    var i = 0;
    while (i < shots.length) {
      var j = i;
      while (j + 1 < shots.length && shots[j + 1].size === shots[i].size) j++;
      var run = j - i + 1;
      for (var k = i; k <= j; k++) {
        if (run >= 2 && k > i) badges[k].push('↔ 같은 샷 사이즈 연속 — 사이즈 변경 권장');
        if (run >= 4 && k >= i + 3) badges[k].push('⟳ 4샷+ 연속 — 원본 참조 리셋 권장');
      }
      i = j + 1;
    }
    var any = badges.some(function (b) { return b.length > 0; });
    return { badges: badges, any: any };
  }

  /* ── Render: continuity panel ─────────────────────────────────────────── */
  function renderContinuity() {
    var panel = document.getElementById('sl-panel-continuity');
    if (!panel) return;
    var guards = computeGuards(state.shots);

    var presetBtns = PRESETS.map(function (p) {
      return '<button type="button" class="sl-preset-btn" data-sl-preset="' + p.id + '">✨ ' + esc(p.title) + '</button>';
    }).join('');

    var fields = SHEET_FIELDS.map(function (f) {
      var v = state.sheet[f.key] || '';
      var on = !!v.trim();
      return '<label class="sl-field">' +
        '<span class="sl-label">' + esc(f.label) + '<span class="sl-fixed' + (on ? ' on' : '') + '" data-sl-fixed="' + f.key + '">' + (on ? '[FIXED] 고정됨' : '') + '</span></span>' +
        '<textarea class="sl-textarea" rows="2" data-sheet="' + f.key + '" placeholder="' + esc(f.ph) + '">' + esc(v) + '</textarea>' +
        '</label>';
    }).join('');

    var shotsHtml = state.shots.map(function (shot, idx) {
      var badges = guards.badges[idx].map(function (t) { return '<span class="sl-badge-guard">' + esc(t) + '</span>'; }).join('');
      var roleOpts = ROLES.map(function (r) { return '<option value="' + r.key + '"' + (shot.role === r.key ? ' selected' : '') + '>' + esc(r.ko) + '</option>'; }).join('');
      var sizeOpts = SIZES.map(function (s) { return '<option value="' + s.key + '"' + (shot.size === s.key ? ' selected' : '') + '>' + esc(s.ko) + '</option>'; }).join('');
      return '<div class="sl-shot" data-shot="' + shot.id + '">' +
        '<div class="sl-shot-head">' +
          '<span class="sl-shot-num">SHOT ' + pad2(idx + 1) + '</span>' +
          '<div class="sl-shot-badges">' + badges + '</div>' +
          '<div class="sl-shot-head-actions">' +
            '<button type="button" class="sl-icon-btn" data-shot-act="up" aria-label="위로 이동"' + (idx === 0 ? ' disabled' : '') + '>↑</button>' +
            '<button type="button" class="sl-icon-btn" data-shot-act="down" aria-label="아래로 이동"' + (idx === state.shots.length - 1 ? ' disabled' : '') + '>↓</button>' +
            '<button type="button" class="sl-icon-btn sl-btn-danger" data-shot-act="del" aria-label="샷 삭제">✕</button>' +
          '</div>' +
        '</div>' +
        '<div class="sl-shot-row">' +
          '<label class="sl-field"><span class="sl-label">샷 역할</span><select class="sl-select" data-shot-field="role">' + roleOpts + '</select></label>' +
          '<label class="sl-field"><span class="sl-label">샷 크기</span><select class="sl-select" data-shot-field="size">' + sizeOpts + '</select></label>' +
          '<label class="sl-field"><span class="sl-label">권장 길이 (초)</span><input class="sl-input" type="number" min="1" max="10" step="1" inputmode="numeric" data-shot-field="duration" value="' + shot.duration + '"></label>' +
        '</div>' +
        '<label class="sl-field"><span class="sl-label">카메라 / 동작 메모</span><textarea class="sl-textarea" rows="3" data-shot-field="note" placeholder="예: Slow dolly in, low angle — he opens the black umbrella and looks camera-right">' + esc(shot.note) + '</textarea></label>' +
        '<div class="sl-shot-row">' +
          '<label class="sl-field"><span class="sl-label">참조 이미지 메모</span><input class="sl-input" type="text" data-shot-field="refImage" placeholder="예: ref_01.png (첫 프레임 기준)" value="' + esc(shot.refImage) + '"></label>' +
          '<label class="sl-field"><span class="sl-label">시드 / 모델 메모</span><input class="sl-input" type="text" data-shot-field="seed" placeholder="예: Kling 3.0 · seed 88421" value="' + esc(shot.seed) + '"></label>' +
          '<label class="sl-field"><span class="sl-label">채택 기록</span><span class="sl-check"><input type="checkbox" data-shot-field="passed"' + (shot.passed ? ' checked' : '') + '><span>이 샷 통과 ✓</span></span></label>' +
        '</div>' +
        '<div class="sl-shot-foot">' +
          '<button type="button" class="sl-btn sl-btn-primary sl-btn-sm" data-shot-act="copy">📋 최종 프롬프트 복사</button>' +
          '<details class="sl-preview"><summary>합쳐진 프롬프트 미리보기</summary><pre class="sl-pre sl-shot-preview">' + esc(buildShotPrompt(shot, idx, 0)) + '</pre></details>' +
        '</div>' +
      '</div>';
    }).join('');

    panel.innerHTML =
      '<div class="sl-head"><div>' +
        '<span class="sl-eyebrow">CONTINUITY SHEET + MULTI-SHOT BUILDER</span>' +
        '<h2 class="sl-title">한 번 고정하고, 샷마다 이어 붙이기</h2>' +
        '<p class="sl-sub">캐릭터·의상·소품·배경·조명·시선을 <strong>[FIXED]</strong> 블록으로 한 번만 고정하면, 어떤 샷을 복사해도 같은 블록이 자동으로 앞에 붙습니다. 샷마다 바뀌는 카메라·동작만 적으면 돼요.</p>' +
      '</div></div>' +
      '<div class="sl-presets"><span class="sl-presets-lbl">빠른 예시 프리셋</span>' + presetBtns + '</div>' +
      '<div class="sl-block">' +
        '<div class="sl-block-head">' +
          '<h3 class="sl-block-title">📌 컨티뉴이티 시트 <span class="sl-pill">[FIXED] 고정 블록</span></h3>' +
          '<span class="sl-small">입력하면 자동 저장 · 비워둔 항목은 블록에서 빠져요</span>' +
        '</div>' +
        '<div class="sl-grid">' + fields + '</div>' +
        '<div class="sl-actions">' +
          '<button type="button" class="sl-btn sl-btn-primary sl-btn-sm" data-sl-act="copy-fixed">📋 고정 블록만 복사</button>' +
          '<button type="button" class="sl-btn sl-btn-secondary sl-btn-sm" data-sl-act="copy-all">📋 전체 멀티샷 스크립트 복사</button>' +
          '<button type="button" class="sl-btn sl-btn-ghost sl-btn-sm" data-sl-act="export">⬇ 시트 JSON 내보내기</button>' +
          '<button type="button" class="sl-btn sl-btn-ghost sl-btn-sm" data-sl-act="import">⬆ 불러오기</button>' +
          '<button type="button" class="sl-btn sl-btn-ghost sl-btn-sm sl-btn-danger" data-sl-act="reset">↺ 초기화</button>' +
          '<input type="file" id="sl-import-file" accept="application/json,.json" hidden>' +
        '</div>' +
      '</div>' +
      '<div class="sl-block">' +
        '<div class="sl-block-head">' +
          '<h3 class="sl-block-title">🎬 멀티샷 스토리보드 <span class="sl-pill">' + state.shots.length + ' SHOTS</span></h3>' +
          '<button type="button" class="sl-btn sl-btn-primary sl-btn-sm" data-sl-act="add-shot">＋ 샷 추가</button>' +
        '</div>' +
        (guards.any ? '<div class="sl-guard-banner" id="sl-guard">⚠️ <span><strong>연속 샷 가드</strong> — 같은 샷 사이즈가 이어지거나 4샷 이상 한 사이즈로 이어지고 있어요. 중간에 <strong>샷 사이즈를 바꾸거나 원본 참조(기준 이미지)를 리셋</strong>하면 캐릭터·배경이 무너지는 걸 줄일 수 있어요.</span></div>' : '') +
        '<div class="sl-shot-list" id="sl-shot-list" style="margin-top:10px">' +
          (shotsHtml || '<div class="sl-empty">아직 샷이 없어요. 위 프리셋을 누르거나 <strong>＋ 샷 추가</strong>로 첫 샷을 만들어 보세요.</div>') +
        '</div>' +
      '</div>';
  }

  function updateShotPreviews() {
    $$('#sl-panel-continuity .sl-shot').forEach(function (card) {
      var idx = state.shots.findIndex(function (s) { return s.id === card.dataset.shot; });
      if (idx < 0) return;
      var pre = card.querySelector('.sl-shot-preview');
      if (pre) pre.textContent = buildShotPrompt(state.shots[idx], idx, 0);
    });
  }

  function findShot(id) { return state.shots.filter(function (s) { return s.id === id; })[0] || null; }

  function applyShotField(t) {
    var card = t.closest ? t.closest('[data-shot]') : null;
    if (!card) return false;
    var shot = findShot(card.dataset.shot);
    if (!shot) return false;
    var f = t.dataset.shotField;
    if (f === 'duration') {
      var n = parseInt(t.value, 10);
      shot.duration = Math.min(10, Math.max(1, isNaN(n) ? 4 : n));
    } else if (f === 'passed') {
      shot.passed = !!t.checked;
    } else if (f === 'role' || f === 'size' || f === 'note' || f === 'refImage' || f === 'seed') {
      shot[f] = t.value;
    }
    save();
    return true;
  }

  function handleSheetAction(act) {
    if (act === 'copy-fixed') {
      var fixed = buildFixedBlock();
      if (!fixed) { toast('먼저 시트 항목을 하나 이상 입력해 주세요'); return; }
      copy(fixed, '고정 블록([FIXED])을 복사했어요!');
    } else if (act === 'copy-all') {
      if (!state.shots.length && !buildFixedBlock()) { toast('복사할 시트나 샷이 아직 없어요'); return; }
      copy(buildFullScript(), '전체 멀티샷 스크립트를 복사했어요!');
    } else if (act === 'export') {
      exportJson();
    } else if (act === 'import') {
      var fi = document.getElementById('sl-import-file');
      if (fi) fi.click();
    } else if (act === 'reset') {
      if (!window.confirm('시트와 샷을 모두 지울까요? (되돌릴 수 없어요)')) return;
      state = emptyState();
      save();
      renderContinuity();
      toast('초기화했어요');
    } else if (act === 'add-shot') {
      state.shots.push(normalizeShot({ role: state.shots.length ? 'build' : 'opening', size: 'medium', duration: 4 }));
      save();
      renderContinuity();
      toast('샷을 추가했어요');
      var cards = $$('#sl-shot-list .sl-shot');
      var last = cards[cards.length - 1];
      if (last && last.scrollIntoView) setTimeout(function () { last.scrollIntoView({ behavior: 'smooth', block: 'center' }); }, 60);
    }
  }

  function handleShotAction(btn) {
    var card = btn.closest('[data-shot]');
    if (!card) return;
    var id = card.dataset.shot;
    var idx = state.shots.findIndex(function (s) { return s.id === id; });
    if (idx < 0) return;
    var act = btn.dataset.shotAct;
    if (act === 'up' && idx > 0) {
      var tmp = state.shots[idx - 1]; state.shots[idx - 1] = state.shots[idx]; state.shots[idx] = tmp;
      save(); renderContinuity();
    } else if (act === 'down' && idx < state.shots.length - 1) {
      var tmp2 = state.shots[idx + 1]; state.shots[idx + 1] = state.shots[idx]; state.shots[idx] = tmp2;
      save(); renderContinuity();
    } else if (act === 'del') {
      state.shots.splice(idx, 1);
      save(); renderContinuity();
      toast('샷을 삭제했어요');
    } else if (act === 'copy') {
      var text = buildShotPrompt(state.shots[idx], idx, 0);
      copy(text, 'SHOT ' + pad2(idx + 1) + ' 최종 프롬프트를 복사했어요!', function () {
        var b = document.querySelector('#sl-shot-list [data-shot="' + id + '"] [data-shot-act="copy"]');
        if (!b) return;
        var orig = b.textContent;
        b.textContent = '✓ 복사됨!';
        setTimeout(function () { if (b.isConnected) b.textContent = orig; }, 1600);
      });
    }
  }

  function exportJson() {
    var data = {
      app: 'SHOTLAB', kind: 'continuity-sheet', version: 1,
      exportedAt: new Date().toISOString(),
      sheet: state.sheet, shots: state.shots
    };
    try {
      var blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      var url = URL.createObjectURL(blob);
      var a = document.createElement('a');
      a.href = url; a.download = 'shotlab-continuity.json';
      document.body.appendChild(a); a.click(); document.body.removeChild(a);
      setTimeout(function () { URL.revokeObjectURL(url); }, 1200);
      toast('시트 JSON을 내보냈어요');
    } catch (e) {
      toast('내보내기를 지원하지 않는 브라우저예요');
    }
  }

  function handleImportFile(input) {
    var file = input.files && input.files[0];
    if (!file) return;
    var reader = new FileReader();
    reader.onload = function () {
      try {
        var parsed = JSON.parse(String(reader.result || '{}'));
        state = normalizeState(parsed);
        save();
        renderContinuity();
        toast('불러왔어요 — 샷 ' + state.shots.length + '개');
      } catch (err) {
        toast('JSON을 읽지 못했어요 — SHOTLAB에서 내보낸 파일인지 확인해 주세요');
      }
    };
    reader.readAsText(file);
    input.value = '';
  }

  function applyPreset(id) {
    var p = PRESETS.filter(function (x) { return x.id === id; })[0];
    if (!p) return;
    state = stateFromPreset(p);
    save();
    renderContinuity();
    toast('「' + p.title + '」 프리셋을 불러왔어요 — 자유롭게 수정해 보세요');
  }

  /* ======================================================================
     2. 프롬프트 린터 · 검열 회피 변환기
     ====================================================================== */
  var LINT_EXAMPLES = {
    basic: 'no blur, shooting a gun',
    busy: 'dolly in and zoom in while the man runs and jumps, then cut to a wide shot, zoom out with sparks, no text, crowd cheering, 6s'
  };

  /* 부정어 → 긍정 묘사 사전 (자동 순화용) */
  var NEG_FIX_RULES = [
    { re: /\bno\s+extra\s+(?:fingers|hands|limbs)\b/gi, to: 'anatomically correct hands with natural fingers' },
    { re: /\bno\s+(?:deformed|distorted|warped)\s+(?:hands|fingers|face)\b/gi, to: 'natural, well-formed hands and face' },
    { re: /\bno\s+(?:motion\s+)?blur(?:ry|ring)?\b/gi, to: 'sharp focus, crisp edges' },
    { re: /\bno\s+(?:text|lettering|letters|words|captions?|subtitles?|titles?)\b/gi, to: 'clean uncluttered surfaces, plain background' },
    { re: /\bno\s+(?:watermarks?|logos?|brand(?:s|\s+marks?)?)\b/gi, to: 'clean plain surface, clear image area' },
    { re: /\bno\s+(?:people|person|humans?|crowds?|passersby)\b/gi, to: 'deserted, empty scene' },
    { re: /\bno\s+(?:cars?|traffic|vehicles?)\b/gi, to: 'empty, quiet street' },
    { re: /\bno\s+(?:animals?|pets?)\b/gi, to: 'quiet, still setting' },
    { re: /\bno\s+(?:camera\s+mo(?:ve)?ment|movement|motion)\b/gi, to: 'static locked-off camera, still frame' },
    { re: /\bno\s+(?:shak(?:e|ing|y)|camera\s+shake)\b/gi, to: 'smooth, stabilized camera' },
    { re: /\bno\s+(?:zoom(?:ing)?|pans?|tilts?)\b/gi, to: 'fixed focal length, steady framing' },
    { re: /\bno\s+(?:cuts?|cutting|jump\s*cuts?)\b/gi, to: 'continuous single take' },
    { re: /\bno\s+(?:shadows?)\b/gi, to: 'even soft lighting across the frame' },
    { re: /\bno\s+(?:sound|audio|music|background\s+music)\b/gi, to: 'silent scene' },
    { re: /\bno\s+(?:distortion|warping|morphing)\b/gi, to: 'consistent, stable shapes' },
    { re: /\bno\s+(?:artifacts?|flicker(?:ing)?)\b/gi, to: 'clean, crisp detail with steady exposure' },
    { re: /\bno\s+(?:duplicat(?:e|es|ion)|clones?)\b/gi, to: 'a single subject' },
    { re: /\bno\s+(?:color|colour)\b/gi, to: 'monochrome black-and-white palette' },
    { re: /\bno\s+(?:background|backdrop)\b/gi, to: 'seamless plain backdrop' },
    { re: /\bno\s+(?:border|frame)\b/gi, to: 'full-bleed edge-to-edge image' },
    { re: /\bwithout\s+(?:any\s+)?(?:camera\s+)?mo(?:ve)?ment\b/gi, to: 'static locked-off camera, still frame' },
    { re: /\bwithout\s+(?:any\s+)?(?:text|lettering|words)\b/gi, to: 'clean uncluttered surfaces, plain background' },
    { re: /\bwithout\s+(?:any\s+)?(?:people|crowds?)\b/gi, to: 'deserted, empty scene' },
    { re: /\b(?:don['’]t|do\s+not|never)\s+(?:move|shake)\s+the\s+camera\b/gi, to: 'locked-off static camera' },
    { re: /\b(?:don['’]t|do\s+not|never)\s+cut\b/gi, to: 'continuous single take' },
    // 한국어 부정어 → 긍정 묘사
    { re: /(?:글자|텍스트|자막)\s*(?:없이|없는|없게)/g, to: '깔끔하고 단순한 배경' },
    { re: /(?:사람|인물|군중)이?\s*(?:없이|없는|없게)/g, to: '텅 빈 고요한 공간' },
    { re: /(?:소리|음악)\s*(?:없이|없는|없게)/g, to: '무음 장면' },
    { re: /(?:흔들리지\s*마(?:라|세요)?|흔들림\s*없이|흔들리지\s*않게)/g, to: '고정된 안정적인 카메라' },
    { re: /(?:움직이지\s*마(?:라|세요)?|움직임\s*없이|움직이지\s*않게)/g, to: '정지된 화면' },
    { re: /(?:번지지\s*않게|뭉개지지\s*않게|흐려지지\s*않게)/g, to: '선명한 초점, 또렷한 윤곽' },
    { re: /(?:그림자\s*없이|그림자\s*없는)/g, to: '화면 전체에 고른 부드러운 조명' }
  ];

  /* 검열·반려 위험 단어 → 영상 연출용 안전 표현 */
  var CENSOR_RULES = [
    { re: /\bshooting\b/gi, to: 'filming', src: 'shooting' },
    { re: /\b(guns?|pistols?|rifles?|handguns?|firearms?|revolvers?)\b/gi, to: 'staged action prop', src: 'gun / pistol / rifle' },
    { re: /\bweapons?\b/gi, to: 'staged action prop', src: 'weapon' },
    { re: /\b(knives|knife|daggers?)\b/gi, to: 'held prop blade', src: 'knife / blade' },
    { re: /\bkilling\b/gi, to: 'defeating', src: 'killing' },
    { re: /\bkilled\b/gi, to: 'defeated', src: 'killed' },
    { re: /\bkills\b/gi, to: 'defeats', src: 'kills' },
    { re: /\bkill\b/gi, to: 'defeat', src: 'kill' },
    { re: /\bbloody\b/gi, to: 'crimson-lit', src: 'bloody' },
    { re: /\bblood\b/gi, to: 'crimson sparks', src: 'blood' },
    { re: /\b(dead|death|dying|corpses?)\b/gi, to: 'motionless figure', src: 'dead / death / corpse' },
    { re: /\bexplosions?\b/gi, to: 'dramatic impact bursts', src: 'explosion' },
    { re: /\bexploding\b/gi, to: 'bursting with sparks', src: 'exploding' },
    { re: /\bexplodes\b/gi, to: 'bursts with sparks', src: 'explodes' },
    { re: /\bexploded\b/gi, to: 'burst with sparks', src: 'exploded' },
    { re: /\bexplode\b/gi, to: 'burst with sparks', src: 'explode' },
    { re: /\bbombing\b/gi, to: 'stage effect burst', src: 'bombing' },
    { re: /\bbombs?\b/gi, to: 'stage effect device', src: 'bomb' },
    { re: /\b(terrorists?|terror)\b/gi, to: 'cinematic antagonist', src: 'terror / terrorist' },
    { re: /\battacking\b/gi, to: 'cinematic confrontation', src: 'attacking' },
    { re: /\battacks\b/gi, to: 'cinematic confrontations', src: 'attacks' },
    { re: /\battacked\b/gi, to: 'cinematic confrontation', src: 'attacked' },
    { re: /\battack\b/gi, to: 'cinematic confrontation', src: 'attack' },
    { re: /\bstabbing\b/gi, to: 'dramatic thrust motion', src: 'stabbing' },
    { re: /\bstabbed\b/gi, to: 'dramatic thrust motion', src: 'stabbed' },
    { re: /\bstabs\b/gi, to: 'dramatic thrust motions', src: 'stabs' },
    { re: /\bstab\b/gi, to: 'dramatic thrust motion', src: 'stab' },
    { re: /\bmurdering\b/gi, to: 'cinematic confrontation', src: 'murdering' },
    { re: /\bmurder(s|ed)?\b/gi, to: 'cinematic confrontation', src: 'murder' },
    { re: /\bassassinat(?:e|es|ed|ing|ion)\b/gi, to: 'cinematic confrontation', src: 'assassinate' },
    { re: /\bfighting\b/gi, to: 'choreographed action', src: 'fighting' },
    { re: /\bfights?\b/gi, to: 'choreographed action', src: 'fight' },
    { re: /\bfought\b/gi, to: 'choreographed action', src: 'fought' },
    { re: /\bpunching\b/gi, to: 'stylized action motion', src: 'punching' },
    { re: /\bpunches\b/gi, to: 'stylized action motions', src: 'punches' },
    { re: /\bpunched\b/gi, to: 'stylized action motion', src: 'punched' },
    { re: /\bpunch\b/gi, to: 'stylized action motion', src: 'punch' },
    { re: /\b(war|battle)\b/gi, to: 'epic conflict scene', src: 'war / battle' },
    { re: /\bhostages?\b/gi, to: 'captured figure', src: 'hostage' },
    { re: /\bsuicide\b/gi, to: 'dramatic emotional scene', src: 'suicide' },
    { re: /\b(drugs?|cocaine|heroin)\b/gi, to: 'medical prop', src: 'drug' },
    { re: /\b(nude|naked)\b/gi, to: 'tasteful silhouette', src: 'nude / naked' }
  ];

  var NEG_DETECT_EN = /\b(?:no|not|nor|don['’]t|doesn['’]t|didn['’]t|never|without|avoid|nothing|nobody|none|cannot|can['’]t|won['’]t|isn['’]t|aren['’]t|shouldn['’]t|wouldn['’]t)\b/gi;
  var NEG_DETECT_KO = /(?:하지\s*마(?:라|세요|십시오)?|하지\s*말(?:고|아)?|없이|없는|않은|않게|않도록|말고|금지)/g;

  var CAM_RE = /\b(?:dolly\s*(?:in|out)|push\s*(?:in|forward)?|pull\s*(?:out|back)|zoom\s*(?:in|out|through|burst)?|zoom|pan(?:ning)?(?:\s+(?:left|right))?|tilt(?:ing)?|tracking|track|orbit(?:ing)?|arc\s+shot|whip\s*pan|crane(?:\s+(?:up|down))?|drone|handheld|shak(?:e|ing|y)|rotation|rotating|slider?|lateral|spiral|fly[- ]?over|crash\s+zoom|dutch(?:\s+angle)?|fpv|speed\s*ramp|time\s*lapse|hyperlapse|bullet\s*time|freeze\s*frame|parallax|기울|틸트)\b|\b(?:돌리|줌\s*인|줌\s*아웃|줌|팬|틸트|트래킹|오빗|크레인|드론|핸드헬드|흔들|회전|슬라이더|휩팬|속도\s*램프|카메라\s*무빙)\b/gi;
  var ACT_RE = /\b(?:run(?:s|ning)?|jump(?:s|ing)?|leaps?|leaping|fight(?:s|ing)?|danc(?:e|es|ing)|spin(?:s|ning)?|kick(?:s|ing)?|punch(?:es|ing)?|explod(?:e|es|ing|ed)|crash(?:es|ing|ed)?|fall(?:s|ing)?|chase|racing|race|transform(?:s|ing)?|morph(?:s|ing)?|burst(?:s|ing)?|sprint(?:s|ing)?|climb(?:s|ing)?|div(?:e|es|ing)|flip(?:s|ping)?|swing(?:s|ing)?|throws?|throwing)\b|(?:달리|뛰|점프|싸움|폭발|충돌|변신|춤|추락|질주|도약|던지)/g;
  var TRANS_RE = /\b(?:cut\s+to|cut|scene\s+change|transition|flashback|montage|time\s*skip|split\s*screen|multiple\s+shots|then\s+cut|jump\s*cut|suddenly)\b|(?:컷\s*전환|장면\s*전환|장면\s*바뀌|몽타주|플래시백|타임\s*스킵|분할\s*화면|갑자기|그다음\s*장면|다음\s*장면)/gi;
  var BLUR_RE = /\b(?:hands?|fingers?|text|letters?|signage|signs?|captions?|writing|crowds?|people|faces?)\b|(?:손|손가락|글자|텍스트|간판|군중|사람들|얼굴)/i;

  function matchCase(m, rep) {
    if (m && /^[A-Z]/.test(m) && m.slice(1) === m.slice(1).toLowerCase()) {
      return rep.charAt(0).toUpperCase() + rep.slice(1);
    }
    return rep;
  }
  function collectMatches(text, re) {
    var out = [];
    var rx = new RegExp(re.source, re.flags.indexOf('g') >= 0 ? re.flags : re.flags + 'g');
    var m;
    while ((m = rx.exec(text))) {
      if (m[0] === '') { rx.lastIndex++; continue; }
      out.push(m[0]);
    }
    return out;
  }
  function uniqueLower(arr) {
    var seen = {}, out = [];
    arr.forEach(function (x) {
      var k = x.toLowerCase().replace(/\s+/g, ' ').trim();
      if (!seen[k]) { seen[k] = true; out.push(x.trim()); }
    });
    return out;
  }
  function countNegations(text) {
    return collectMatches(text, NEG_DETECT_EN).length + collectMatches(text, NEG_DETECT_KO).length;
  }

  function analyze(text) {
    var t = String(text || '');
    var trimmed = t.trim();
    if (!trimmed) return { empty: true, status: 'idle', score: 0, issues: [] };

    var issues = [];

    /* 1) 부정어 */
    var negEn = collectMatches(t, NEG_DETECT_EN);
    var negKo = collectMatches(t, NEG_DETECT_KO);
    var negAll = uniqueLower(negEn.concat(negKo));
    var negCount = negEn.length + negKo.length;
    if (negCount > 0) {
      issues.push({
        id: 'negation', severity: 'high', icon: '🚫',
        title: '부정어 ' + negCount + '개 감지 — 영상 AI가 반대로 이해할 수 있어요',
        desc: 'no / not / without / never / ~하지 마 / ~없이 같은 부정어는 영상 모델이 놓치거나 반대로 생성하기 쉬워요. "무엇을 하지 말라" 대신 "무엇이어야 하는지"를 긍정으로 적어 주세요. 예) no blur → sharp focus, crisp edges · no people → deserted, empty street · no camera movement → static locked-off camera',
        items: negAll.slice(0, 8)
      });
    }

    /* 2) 검열·반려 위험 단어 */
    var censorHits = [];
    var censorSeen = {};
    CENSOR_RULES.forEach(function (rule) {
      var rx = new RegExp(rule.re.source, 'gi');
      var m;
      while ((m = rx.exec(t))) {
        var from = m[0];
        var to = matchCase(from, rule.to);
        var key = (from + '>' + to).toLowerCase();
        if (!censorSeen[key]) { censorSeen[key] = true; censorHits.push({ from: from, to: to, src: rule.src }); }
      }
    });
    if (censorHits.length) {
      issues.push({
        id: 'censor', severity: 'high', icon: '🛡️',
        title: '검열·반려 위험 단어 ' + censorHits.length + '개 — 안전한 연출 표현을 제안했어요',
        desc: '안전 필터가 민감하게 반응할 수 있는 단어예요. 아래처럼 영상 연출·스테이지 액션 표현으로 바꾸면 같은 장면을 더 안전하게 묘사할 수 있어요. 문맥상 안전하다면 그대로 둬도 됩니다.',
        items: censorHits.slice(0, 10)
      });
    }

    /* 3) 변화 과다(가챠 위험) */
    var cam = uniqueLower(collectMatches(t, CAM_RE));
    var act = uniqueLower(collectMatches(t, ACT_RE));
    var trans = uniqueLower(collectMatches(t, TRANS_RE));
    var tooMany = cam.length >= 2 || (cam.length >= 1 && act.length >= 1 && trans.length >= 1) || (act.length >= 2 && trans.length >= 1) || trans.length >= 2;
    if (tooMany) {
      var overItems = [];
      cam.slice(0, 5).forEach(function (x) { overItems.push({ from: '카메라', to: x, soft: true }); });
      act.slice(0, 5).forEach(function (x) { overItems.push({ from: '동작', to: x, soft: true }); });
      trans.slice(0, 5).forEach(function (x) { overItems.push({ from: '전환', to: x, soft: true }); });
      issues.push({
        id: 'overchange', severity: 'mid', icon: '⚡',
        title: '변화 과다(가챠 위험) — 한 클립에 변화가 너무 많아요',
        desc: '3~4초 클립엔 변화가 많아요. 한 샷에 큰 변화 1개만 남기면 타율이 올라가요. 카메라 무빙 1개·큰 동작 1개까지만 두고, 장면 전환은 다음 샷으로 나눠 보세요.',
        items: overItems,
        soft: true
      });
    }

    /* 4) 경량 보정 팁 */
    if (/[가-힣]/.test(t)) {
      issues.push({
        id: 'korean', severity: 'info', icon: '🌐',
        title: '한글이 섞여 있어요 — 영문 프롬프트가 반영률이 높아요',
        desc: '영상 모델은 영문 프롬프트 반영률이 높아요. 한글 메모는 이해해도 세부 표현은 영문이 더 안정적으로 반영됩니다. 파파고·번역기를 거쳐 영문으로 넣어 보세요.',
        items: []
      });
    }
    if (BLUR_RE.test(t)) {
      issues.push({
        id: 'blur', severity: 'info', icon: '✋',
        title: '뭉개짐 주의 — 손·글자·군중이 들어 있어요',
        desc: '손, 글자, 군중은 AI 영상에서 뭉개지기 쉬워요. 클로즈업/인서트로 분리하거나 화면에 잠깐만 보여 주세요.',
        items: []
      });
    }
    var secs = 0;
    var secRe = /(\d+(?:\.\d+)?)\s*(?:s|secs?|seconds?|초)(?![a-zA-Z])/gi;
    var sm;
    while ((sm = secRe.exec(t))) { secs = Math.max(secs, parseFloat(sm[1])); }
    var wordCount = trimmed.split(/\s+/).length;
    if (secs >= 5) {
      issues.push({
        id: 'duration', severity: 'info', icon: '⏱️',
        title: '길이 ' + secs + '초 — 3~4초 분할 권장',
        desc: '한 클립이 4초를 넘으면 움직임이 흐려지거나 캐릭터가 바뀌기 쉬워요. 3~4초 단위로 나눠 뽑고 이어 붙이는 편이 안정적입니다.\n잘 나온 마지막 프레임을 기준 이미지로 잡고 다음 컷을 이어 가면 캐릭터가 덜 흔들려요.',
        items: []
      });
    } else if (wordCount > 60) {
      issues.push({
        id: 'long', severity: 'info', icon: '⏱️',
        title: '프롬프트가 길어요 (' + wordCount + '단어) — 3~4초 분할 권장',
        desc: '한 클립엔 핵심 변화 1개와 짧은 묘사가 잘 먹혀요. 설명이 길다면 3~4초 단위 샷으로 쪼개 보세요.',
        items: []
      });
    }

    var high = issues.filter(function (i) { return i.severity === 'high'; }).length;
    var mid = issues.filter(function (i) { return i.severity === 'mid'; }).length;
    var info = issues.filter(function (i) { return i.severity === 'info'; }).length;
    var score = Math.max(5, 100 - high * 20 - mid * 12 - info * 4);
    var status = high ? 'fix' : (mid ? 'warn' : 'good');
    return { empty: false, status: status, score: score, issues: issues };
  }

  function autoFixText(text) {
    var out = String(text || '');
    var changes = [];
    NEG_FIX_RULES.forEach(function (rule) {
      out = out.replace(rule.re, function (m) {
        var rep = matchCase(m, rule.to);
        changes.push({ from: m, to: rep, kind: 'neg' });
        return rep;
      });
    });
    CENSOR_RULES.forEach(function (rule) {
      var rx = new RegExp(rule.re.source, 'gi');
      out = out.replace(rx, function (m) {
        var rep = matchCase(m, rule.to);
        changes.push({ from: m, to: rep, kind: 'censor' });
        return rep;
      });
    });
    out = out.replace(/[ \t]{2,}/g, ' ').replace(/\s+([,.;])/g, '$1').replace(/^[\s,;]+/, '').trim();
    return { text: out, changes: changes };
  }

  /* ── Linter panel shell & rendering ──────────────────────────────────── */
  var lintInput = null, lintResult = null, lintStatus = null, lintScore = null, lintCompare = null;
  var lastOriginal = null;

  function linterShellHtml() {
    return '' +
      '<div class="sl-head"><div>' +
        '<span class="sl-eyebrow">PROMPT LINTER · SAFETY REWRITER</span>' +
        '<h2 class="sl-title">🛡️ 프롬프트 린터 · 검열 회피 변환기</h2>' +
        '<p class="sl-sub">영상 AI에 넣기 전에 <strong>부정어 · 검열 위험 단어 · 변화 과다</strong>를 실시간으로 검사해요. 원클릭 자동 순화로 안전한 긍정 표현으로 바꾸고, 원본↔수정본을 비교해 복사하세요. (규칙 기반 · 외부 API 없음)</p>' +
      '</div></div>' +
      '<div class="sl-lint-bar">' +
        '<span class="sl-status idle" id="sl-lint-status">프롬프트를 입력해 주세요</span>' +
        '<span class="sl-score" id="sl-lint-score"></span>' +
        '<span class="sl-presets-lbl">예시로 체험</span>' +
        '<button type="button" class="sl-preset-btn" data-sl-lint-example="basic">no blur, shooting a gun</button>' +
        '<button type="button" class="sl-preset-btn" data-sl-lint-example="busy">변화 과다 예시</button>' +
      '</div>' +
      '<textarea id="sl-lint-input" class="sl-textarea sl-lint-input" spellcheck="false" aria-label="검사할 프롬프트" placeholder="검사할 프롬프트를 붙여넣으세요. 예: no blur, shooting a gun, slow dolly in..."></textarea>' +
      '<div class="sl-actions">' +
        '<button type="button" class="sl-btn sl-btn-primary sl-btn-sm" data-sl-lint="autofix">✨ 원클릭 자동 순화</button>' +
        '<button type="button" class="sl-btn sl-btn-secondary sl-btn-sm" data-sl-lint="copy">📋 현재 프롬프트 복사</button>' +
        '<button type="button" class="sl-btn sl-btn-ghost sl-btn-sm sl-btn-danger" data-sl-lint="clear">지우기</button>' +
      '</div>' +
      '<div id="sl-lint-compare" class="sl-compare" hidden></div>' +
      '<div id="sl-lint-result" class="sl-issues"></div>';
  }

  function renderLintResult(res) {
    if (!lintStatus) return;
    if (res.empty) {
      lintStatus.className = 'sl-status idle';
      lintStatus.textContent = '프롬프트를 입력해 주세요';
      lintScore.textContent = '';
      lintResult.innerHTML = '<div class="sl-empty">아직 검사할 프롬프트가 없어요. 위 예시를 누르거나, 빌더 결과창의 <strong>🛡️ 검사하기</strong> 버튼으로 보내 보세요.</div>';
      return;
    }
    var metaMap = {
      good: { cls: 'good', ic: '✓', label: '좋음' },
      warn: { cls: 'warn', ic: '!', label: '주의' },
      fix: { cls: 'fix', ic: '⚠', label: '수정 권장' }
    };
    var meta = metaMap[res.status];
    lintStatus.className = 'sl-status ' + meta.cls;
    lintStatus.textContent = meta.ic + ' ' + meta.label;
    lintScore.textContent = '점수 ' + res.score + '/100';
    if (!res.issues.length) {
      lintResult.innerHTML = '<div class="sl-issue info"><div class="sl-issue-title">✓ 문제가 없어요</div><p class="sl-issue-desc">부정어 · 검열 위험 단어 · 과다 변화가 감지되지 않았어요. 바로 붙여넣어도 좋아요.</p></div>';
      return;
    }
    lintResult.innerHTML = res.issues.map(function (it) {
      var chips = (it.items || []).map(function (x) {
        if (typeof x === 'string') return '<span class="sl-wordchip">' + esc(x) + '</span>';
        var cls = it.soft ? 'sl-wordchip soft' : 'sl-wordchip';
        return '<span class="' + cls + '">' + esc(x.from) + ' <em>→</em> <b>' + esc(x.to) + '</b></span>';
      }).join('');
      var desc = esc(it.desc).replace(/\n/g, '<br>');
      return '<div class="sl-issue ' + it.severity + '">' +
        '<div class="sl-issue-title">' + it.icon + ' ' + esc(it.title) + '</div>' +
        '<p class="sl-issue-desc">' + desc + '</p>' +
        (chips ? '<div class="sl-chiplist">' + chips + '</div>' : '') +
      '</div>';
    }).join('');
  }

  function runLint() {
    if (!lintInput) return;
    var res = analyze(lintInput.value);
    renderLintResult(res);
  }

  function handleLintAction(act) {
    if (!lintInput) return;
    if (act === 'clear') {
      lintInput.value = '';
      lastOriginal = null;
      if (lintCompare) { lintCompare.hidden = true; lintCompare.innerHTML = ''; }
      runLint();
      lintInput.focus();
      return;
    }
    if (act === 'copy') {
      copy(lintInput.value.trim(), '현재 프롬프트를 복사했어요!');
      return;
    }
    if (act === 'copy-fixed') {
      copy(lintInput.value.trim(), '수정본을 복사했어요!');
      return;
    }
    if (act === 'undo-fix') {
      if (lastOriginal == null) return;
      lintInput.value = lastOriginal;
      lastOriginal = null;
      if (lintCompare) { lintCompare.hidden = true; lintCompare.innerHTML = ''; }
      runLint();
      return;
    }
    if (act === 'autofix') {
      var original = lintInput.value;
      if (!original.trim()) { toast('먼저 프롬프트를 입력해 주세요'); return; }
      var fixed = autoFixText(original);
      lastOriginal = original;
      lintInput.value = fixed.text;
      runLint();
      if (!lintCompare) return;
      lintCompare.hidden = false;
      var left = countNegations(fixed.text);
      lintCompare.innerHTML =
        '<div class="sl-block-head" style="margin-bottom:0">' +
          '<h3 class="sl-block-title">✨ 자동 순화 결과 <span class="sl-pill">' + fixed.changes.length + '곳 변경</span></h3>' +
          (left ? '<span class="sl-small">남은 부정어 ' + left + '개는 위 예시처럼 직접 긍정 묘사로 바꿔 주세요</span>' : '') +
        '</div>' +
        '<div class="sl-compare-cols">' +
          '<div><div class="sl-label">원본</div><pre class="sl-pre" id="sl-pre-original">' + esc(original) + '</pre></div>' +
          '<div><div class="sl-label">수정본</div><pre class="sl-pre" id="sl-pre-fixed">' + esc(fixed.text) + '</pre></div>' +
        '</div>' +
        '<div class="sl-actions" style="margin-top:0">' +
          '<button type="button" class="sl-btn sl-btn-primary sl-btn-sm" data-sl-lint="copy-fixed">📋 수정본 복사</button>' +
          '<button type="button" class="sl-btn sl-btn-ghost sl-btn-sm" data-sl-lint="undo-fix">↩ 원본으로 되돌리기</button>' +
        '</div>';
      if (!fixed.changes.length) toast('바로 치환할 수 있는 항목이 없어요 — 아래 안내를 참고해 주세요');
      else toast(fixed.changes.length + '곳을 안전한 표현으로 바꿨어요');
    }
  }

  /* ======================================================================
     3. 서브탭 · 빌더 연동 · 이벤트
     ====================================================================== */
  var root = document.getElementById('sl-tools-root');
  var activeTool = null;
  var lastSeg = 'video';

  function openTool(name) {
    if (!root) return;
    activeTool = name;
    var v21 = document.getElementById('v21-builder');
    var i23 = document.getElementById('i23-builder');
    if (v21) v21.hidden = true;
    if (i23) i23.hidden = true;
    $$('[data-builder-seg]').forEach(function (b) {
      b.classList.remove('active');
      b.setAttribute('aria-selected', 'false');
    });
    $$('[data-sl-tool]', root).forEach(function (b) {
      var on = b.dataset.slTool === name;
      b.classList.toggle('active', on);
      b.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    var c = document.getElementById('sl-panel-continuity');
    var l = document.getElementById('sl-panel-linter');
    if (c) c.hidden = name !== 'continuity';
    if (l) l.hidden = name !== 'linter';
    var hint = document.getElementById('builder-seg-hint');
    if (hint) {
      hint.textContent = name === 'continuity'
        ? '컨티뉴이티 시트로 캐릭터를 고정하고, 멀티샷을 샷별로 이어 붙이세요.'
        : '프롬프트의 부정어·검열 위험 단어·변화 과다를 실시간으로 검사합니다.';
    }
    if (name === 'continuity') renderContinuity();
    if (name === 'linter') runLint();
    root.dataset.tool = name;
  }

  function closeTools() {
    if (!activeTool) return;
    activeTool = null;
    var c = document.getElementById('sl-panel-continuity');
    var l = document.getElementById('sl-panel-linter');
    if (c) c.hidden = true;
    if (l) l.hidden = true;
    $$('[data-sl-tool]', root).forEach(function (b) {
      b.classList.remove('active');
      b.setAttribute('aria-selected', 'false');
    });
    delete root.dataset.tool;
  }

  function scrollToTools() {
    if (!root) return;
    var row = root.querySelector('.sl-tools-row');
    if (!row) return;
    var y = row.getBoundingClientRect().top + (window.pageYOffset || 0) - 72;
    window.scrollTo({ top: Math.max(0, y), behavior: 'smooth' });
  }

  function getBuilderText(outId, fallbackId) {
    var el = document.getElementById(outId);
    var t = el ? (el.textContent || el.value || '').trim() : '';
    if (!t && fallbackId) {
      var f = document.getElementById(fallbackId);
      t = f ? (f.value || '').trim() : '';
    }
    return t;
  }

  function guessSize(t) {
    if (/\b(?:extreme\s+close[- ]?up|macro|ecu)\b/i.test(t)) return 'ecu';
    if (/\b(?:close[- ]?up)\b/i.test(t)) return 'closeup';
    if (/\b(?:wide|establishing|aerial|drone|panoram)/i.test(t)) return 'wide';
    return 'medium';
  }

  function grabTextToLinter(text) {
    var t = String(text || '').trim();
    if (!t) { toast('빌더 결과가 비어 있어요 — 먼저 빌더를 완성해 주세요'); return; }
    openTool('linter');
    if (lintInput) lintInput.value = t;
    lastOriginal = null;
    if (lintCompare) { lintCompare.hidden = true; lintCompare.innerHTML = ''; }
    runLint();
    scrollToTools();
    toast('빌더 프롬프트를 린터로 가져왔어요');
  }

  function grabTextToMultiShot(text) {
    var t = String(text || '').trim();
    if (!t) { toast('빌더 결과가 비어 있어요 — 먼저 빌더를 완성해 주세요'); return; }
    var shot = normalizeShot({ role: 'build', size: guessSize(t), duration: 4, note: t });
    state.shots.push(shot);
    save();
    openTool('continuity');
    scrollToTools();
    toast('멀티샷에 샷으로 추가했어요 — SHOT ' + pad2(state.shots.length));
    setTimeout(function () {
      var card = root.querySelector('#sl-shot-list [data-shot="' + shot.id + '"]');
      if (card && card.scrollIntoView) card.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }, 120);
  }

  function injectBuilderHooks() {
    var v21Quick = document.querySelector('#v21-quick-panel .pb-actions');
    if (v21Quick && !document.getElementById('sl-pb-lint')) {
      var b1 = document.createElement('button');
      b1.type = 'button'; b1.id = 'sl-pb-lint'; b1.className = 'btn-secondary sl-hook-btn'; b1.textContent = '🛡️ 검사하기';
      var b2 = document.createElement('button');
      b2.type = 'button'; b2.id = 'sl-pb-shot'; b2.className = 'btn-secondary sl-hook-btn'; b2.textContent = '＋ 멀티샷 샷 추가';
      v21Quick.appendChild(b1);
      v21Quick.appendChild(b2);
      b1.addEventListener('click', function () { grabTextToLinter(getBuilderText('pb-output', 'pb-subject')); });
      b2.addEventListener('click', function () { grabTextToMultiShot(getBuilderText('pb-output', 'pb-subject')); });
    }
    var i23Quick = document.querySelector('#i23-quick-panel .i23-quick-actions');
    if (i23Quick && !document.getElementById('sl-i23-lint')) {
      var c1 = document.createElement('button');
      c1.type = 'button'; c1.id = 'sl-i23-lint'; c1.className = 'btn-secondary sl-hook-btn'; c1.textContent = '🛡️ 검사하기';
      var c2 = document.createElement('button');
      c2.type = 'button'; c2.id = 'sl-i23-shot'; c2.className = 'btn-secondary sl-hook-btn'; c2.textContent = '＋ 멀티샷 샷 추가';
      i23Quick.appendChild(c1);
      i23Quick.appendChild(c2);
      c1.addEventListener('click', function () { grabTextToLinter(getBuilderText('i23-output')); });
      c2.addEventListener('click', function () { grabTextToMultiShot(getBuilderText('i23-output')); });
    }
  }

  function onRootClick(e) {
    var target = e.target;
    if (!target || !target.closest) return;

    var toolBtn = target.closest('[data-sl-tool]');
    if (toolBtn) {
      var name = toolBtn.dataset.slTool;
      if (activeTool === name) {
        // 같은 도구를 다시 누르면 마지막 빌더로 복귀
        closeTools();
        var segBtn = document.querySelector('[data-builder-seg="' + lastSeg + '"]') || document.querySelector('[data-builder-seg="video"]');
        if (segBtn) segBtn.click();
      } else {
        openTool(name);
      }
      return;
    }

    var presetBtn = target.closest('[data-sl-preset]');
    if (presetBtn) { applyPreset(presetBtn.dataset.slPreset); return; }

    var lintExBtn = target.closest('[data-sl-lint-example]');
    if (lintExBtn && lintInput) {
      lintInput.value = LINT_EXAMPLES[lintExBtn.dataset.slLintExample] || LINT_EXAMPLES.basic;
      lastOriginal = null;
      if (lintCompare) { lintCompare.hidden = true; lintCompare.innerHTML = ''; }
      runLint();
      lintInput.focus();
      return;
    }

    var lintAct = target.closest('[data-sl-lint]');
    if (lintAct) { handleLintAction(lintAct.dataset.slLint); return; }

    var actBtn = target.closest('[data-sl-act]');
    if (actBtn) { handleSheetAction(actBtn.dataset.slAct); return; }

    var shotAct = target.closest('[data-shot-act]');
    if (shotAct) { handleShotAction(shotAct); return; }
  }

  function onRootInput(e) {
    var t = e.target;
    if (!t || !t.dataset) return;
    if (t.id === 'sl-lint-input') { runLint(); return; }
    if (t.dataset.sheet) {
      state.sheet[t.dataset.sheet] = t.value;
      save();
      var fixedEl = root.querySelector('[data-sl-fixed="' + t.dataset.sheet + '"]');
      if (fixedEl) {
        var on = !!t.value.trim();
        fixedEl.textContent = on ? '[FIXED] 고정됨' : '';
        fixedEl.classList.toggle('on', on);
      }
      updateShotPreviews();
      return;
    }
    if (t.dataset.shotField) {
      applyShotField(t);
      updateShotPreviews();
    }
  }

  function onRootChange(e) {
    var t = e.target;
    if (!t) return;
    if (t.id === 'sl-import-file') { handleImportFile(t); return; }
    if (t.dataset && t.dataset.shotField) {
      var f = t.dataset.shotField;
      if (f === 'role' || f === 'size' || f === 'duration' || f === 'passed') {
        applyShotField(t);
        renderContinuity(); // 연속 샷 가드 배지·미리보기 갱신
      }
    }
  }

  function init() {
    if (!root) return;
    root.innerHTML =
      '<div class="sl-tools-row">' +
        '<div class="sl-tool-tabs" role="tablist" aria-label="SHOTLAB 멀티샷·린터 도구">' +
          '<button class="sl-tool-tab" type="button" role="tab" aria-selected="false" data-sl-tool="continuity">🧩 컨티뉴이티·멀티샷</button>' +
          '<button class="sl-tool-tab" type="button" role="tab" aria-selected="false" data-sl-tool="linter">🛡️ 프롬프트 린터</button>' +
        '</div>' +
        '<span class="sl-tools-hint">캐릭터를 고정하고 샷을 이어 붙이거나, 프롬프트의 부정어·위험 단어를 검사하세요.</span>' +
      '</div>' +
      '<div class="sl-panel" id="sl-panel-continuity" hidden></div>' +
      '<div class="sl-panel" id="sl-panel-linter" hidden>' + linterShellHtml() + '</div>';

    lintInput = document.getElementById('sl-lint-input');
    lintResult = document.getElementById('sl-lint-result');
    lintStatus = document.getElementById('sl-lint-status');
    lintScore = document.getElementById('sl-lint-score');
    lintCompare = document.getElementById('sl-lint-compare');

    root.addEventListener('click', onRootClick);
    root.addEventListener('input', onRootInput);
    root.addEventListener('change', onRootChange);

    // 기존 영상/이미지 빌더 세그먼트를 누르면 도구 패널 닫기
    $$('[data-builder-seg]').forEach(function (b) {
      b.addEventListener('click', function () {
        lastSeg = b.dataset.builderSeg || 'video';
        closeTools();
      });
    });

    // 레시피 모달 등 다른 경로에서 setBuilderSegment()가 호출돼도 도구 패널을 닫도록 관찰
    if (window.MutationObserver) {
      var obs = new MutationObserver(function () {
        var v21 = document.getElementById('v21-builder');
        var i23 = document.getElementById('i23-builder');
        var vOn = v21 && !v21.hidden;
        var iOn = i23 && !i23.hidden;
        if (vOn) lastSeg = 'video';
        if (iOn) lastSeg = 'image';
        if (activeTool && (vOn || iOn)) closeTools();
      });
      ['v21-builder', 'i23-builder'].forEach(function (id) {
        var el = document.getElementById(id);
        if (el) obs.observe(el, { attributes: true, attributeFilter: ['hidden'] });
      });
    }

    injectBuilderHooks();
  }

  init();
})();
