/* ═══════════════════════════════════════════════════
   AutoSocial AI — Application Logic v2.0
   Theme: Soft Sage Light | Redesigned UI
   Compatible with redesigned index.html + main.css
═══════════════════════════════════════════════════ */

'use strict';

// ─── STATE ─────────────────────────────────────────
const state = {
  currentLang: 'en',
  uploadedImage: null,
  uploadedFile: null,
  aiAnalysis: null,
  generatedCaptions: {},
  selectedPlatforms: [],
  currentPreviewPlatform: 'instagram',
  contentType: 'image',
  carouselSlots: [],
  calendarMonth: new Date().getMonth(),
  calendarYear: new Date().getFullYear(),
  scheduledPosts: [],
};

// ─── PLATFORM CONFIG ────────────────────────────────
const PLATFORMS = {
  instagram: { name: 'Instagram', icon: '📸', charLimit: 2200,  color: '#c2185b' },
  facebook:  { name: 'Facebook',  icon: '🔵', charLimit: 63206, color: '#1565c0' },
  linkedin:  { name: 'LinkedIn',  icon: '🔷', charLimit: 3000,  color: '#0d47a1' },
  twitter:   { name: 'Twitter/X', icon: '🐦', charLimit: 280,   color: '#0277bd' },
  youtube:   { name: 'YouTube',   icon: '▶️', charLimit: 5000,  color: '#b71c1c' },
};

// ─── SAMPLE CAPTIONS ────────────────────────────────
const SAMPLE_CAPTIONS = {
  en: {
    instagram: `✨ Bringing your vision to life, one post at a time. Our latest collection is here and it's everything we dreamed of. Tap the link in bio to explore. What's your favourite piece? Drop it below! 👇`,
    facebook:  `We're thrilled to share something special with you today! Our newest launch is live and we can't wait to hear what you think. Every detail has been crafted with care, passion, and our community in mind. Head over to our website to explore the full collection!`,
    linkedin:  `Proud to announce our latest innovation set to transform social media automation. After months of research and real-world testing, we're confident this solution addresses the core pain points businesses face today.`,
    twitter:   `Just dropped something big 🚀 Our new collection is LIVE. Go check it out before it sells out! #NewLaunch #MustHave`,
    youtube:   `Welcome back! In today's video, we're giving you an exclusive first look at our brand new collection. Don't forget to like and subscribe!`,
  },
  ta: {
    instagram: `✨ உங்கள் கனவை நனவாக்குகிறோம்! எங்களின் புதிய தொகுப்பு வந்தாச்சு 🎉 Bio-ல் உள்ள link-ஐ click செய்து பாருங்கள். உங்கள் பிடித்தமான piece எது? 👇`,
    facebook:  `நண்பர்களே! இன்று உங்களுடன் ஒரு சிறப்பான விஷயம் பகிர்ந்துக்கொள்கிறோம். எங்களின் புதிய launch நேரடியாக வந்துவிட்டது! முழு collection-ஐயும் பார்க்க எங்கள் website-க்கு வாருங்கள்.`,
    linkedin:  `தமிழகத்தில் AI-சக்தி வாய்ந்த சமூக ஊடக automation-ஐ மாற்றியமைக்கும் நவீன தீர்வை அறிமுகப்படுத்துவதில் பெருமைப்படுகிறோம்.`,
    twitter:   `புதிய launch 🚀 வந்தாச்சு! இப்போதே பாருங்கள்! #புதியது #MustHave`,
    youtube:   `வணக்கம்! இன்றைய video-வில் எங்களின் புதிய collection-ஐ முதன்முதலாக உங்களுக்குக் காட்டுகிறோம்!`,
  },
};

const SAMPLE_HASHTAGS = [
  '#AutoSocialAI', '#SocialMediaAutomation', '#AIMarketing', '#DigitalMarketing',
  '#ContentCreator', '#SocialMediaMarketing', '#GrowthHacking', '#StartupIndia',
  '#MadeInTamilNadu', '#AITools', '#SmallBusiness', '#NewLaunch', '#Trending',
  '#MarketingTips', '#BrandGrowth', '#ContentStrategy',
];

// ─── PAGE ROUTING ───────────────────────────────────
function showPage(pageId) {
  document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
  const page = document.getElementById(`page-${pageId}`);
  if (page) page.classList.add('active');
  window.scrollTo(0, 0);
}

// ─── DASHBOARD TAB SWITCHING ────────────────────────
function switchTab(tabId) {
  // Hide all tab panels
  document.querySelectorAll('.tab-content').forEach(t => t.classList.remove('active'));

  // Deactivate all nav tabs (desktop + mobile)
  document.querySelectorAll('.nav-tab').forEach(n => {
    n.classList.remove('active');
    n.setAttribute('aria-selected', 'false');
  });
  document.querySelectorAll('.mobile-nav-item').forEach(n => n.classList.remove('active'));

  // Show selected tab panel
  const tab = document.getElementById(`tab-${tabId}`);
  if (tab) tab.classList.add('active');

  // Activate matching nav tab
  const navTab = document.getElementById(`navTab${capitalize(tabId)}`);
  if (navTab) {
    navTab.classList.add('active');
    navTab.setAttribute('aria-selected', 'true');
  }
  const mobileTab = document.getElementById(`mobileTab${capitalize(tabId)}`);
  if (mobileTab) mobileTab.classList.add('active');

  // Lazy-load tab data
  if (tabId === 'dashboard') loadDashboard();
  if (tabId === 'schedule')  renderCalendar();
  if (tabId === 'history')   renderHistory();
}

function capitalize(s) {
  return s.charAt(0).toUpperCase() + s.slice(1);
}

// ─── MOBILE NAV ─────────────────────────────────────
function openMobileNav() {
  document.getElementById('mobileNavSheet').classList.add('open');
  document.getElementById('mobileNavOverlay').classList.add('open');
  document.getElementById('hamburgerBtn').setAttribute('aria-expanded', 'true');
}

function closeMobileNav() {
  document.getElementById('mobileNavSheet').classList.remove('open');
  document.getElementById('mobileNavOverlay').classList.remove('open');
  document.getElementById('hamburgerBtn').setAttribute('aria-expanded', 'false');
}

// ─── CONTENT TYPE ───────────────────────────────────
function selectContentType(type, btn) {
  state.contentType = type;
  document.querySelectorAll('.ctype-tab').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');

  const mediaSection  = document.getElementById('mediaSection');
  const singleUpload  = document.getElementById('singleImageUpload');
  const carouselUpload = document.getElementById('carouselUpload');
  const mediaLabel    = document.getElementById('mediaStepLabel');

  if (type === 'text') {
    mediaSection.style.display = 'none';
  } else {
    mediaSection.style.display = '';
    if (type === 'carousel') {
      singleUpload.classList.add('hidden');
      carouselUpload.classList.remove('hidden');
      mediaLabel.textContent = 'Upload images (carousel)';
    } else {
      singleUpload.classList.remove('hidden');
      carouselUpload.classList.add('hidden');
      mediaLabel.textContent = type === 'image-text' ? 'Upload image' : 'Upload image';
    }
  }
}

// ─── FILE UPLOAD ────────────────────────────────────
function handleDragOver(e) {
  e.preventDefault();
  document.getElementById('uploadZone').classList.add('drag-over');
}

function handleDrop(e) {
  e.preventDefault();
  document.getElementById('uploadZone').classList.remove('drag-over');
  const file = e.dataTransfer.files[0];
  if (file && file.type.startsWith('image/')) processImageFile(file);
}

function handleFileSelect(event) {
  const file = event.target.files[0];
  if (file) processImageFile(file);
}

function processImageFile(file) {
  // Duplicate check by name+size
  const key = `${file.name}_${file.size}`;
  if (state.uploadedFile && `${state.uploadedFile.name}_${state.uploadedFile.size}` === key) {
    showToast('This image is already uploaded.', 'warning');
    return;
  }

  state.uploadedFile = file;
  state.uploadedImage = file;

  const reader = new FileReader();
  reader.onload = (e) => {
    const preview = document.getElementById('uploadPreview');
    preview.src = e.target.result;
    preview.classList.remove('hidden');

    const zone = document.getElementById('uploadZone');
    zone.style.display = 'none';

    document.getElementById('aiAnalysis').classList.remove('hidden');
    simulateAIAnalysis();
    updatePhonePreview();
  };
  reader.readAsDataURL(file);
}

// ─── CAROUSEL SLOT UPLOAD ───────────────────────────
let currentSlotIndex = 0;

function triggerSlotUpload(index) {
  currentSlotIndex = index;
  document.getElementById('slotFileInput').click();
}

function handleSlotFileSelect(event) {
  const file = event.target.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = (e) => {
    state.carouselSlots[currentSlotIndex] = e.target.result;
    const slot = document.querySelectorAll('.img-slot')[currentSlotIndex];
    if (slot) {
      slot.innerHTML = `<img src="${e.target.result}" alt="Slot ${currentSlotIndex + 1}"><span class="img-slot-num">${currentSlotIndex + 1}</span>`;
    }
    // Auto-add slot if all filled
    const slots = document.getElementById('imgSlots');
    const allSlots = slots.querySelectorAll('.img-slot');
    if (currentSlotIndex === allSlots.length - 1 && allSlots.length < 10) {
      const next = document.createElement('div');
      next.className = 'img-slot';
      next.onclick = () => triggerSlotUpload(allSlots.length);
      next.innerHTML = `<svg width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24"><path d="M12 5v14M5 12h14"/></svg><span class="img-slot-num">${allSlots.length + 1}</span>`;
      slots.appendChild(next);
    }
  };
  reader.readAsDataURL(file);
  event.target.value = '';
}

// ─── AI ANALYSIS SIMULATION ─────────────────────────
function simulateAIAnalysis() {
  const analyzing = document.getElementById('aiAnalyzing');
  const result    = document.getElementById('aiResult');
  analyzing.classList.remove('hidden');
  result.classList.add('hidden');

  setTimeout(() => {
    analyzing.classList.add('hidden');
    result.classList.remove('hidden');

    document.getElementById('aiDescription').textContent =
      'Detected: Product photography with vibrant colours. Well-lit image suitable for commercial use. High engagement potential on Instagram and Facebook. Content is brand-safe and approved for all platforms.';

    const tags = ['Product', 'Commercial', 'Brand-Safe', 'High Quality', 'Warm Tones', 'Rule of Thirds'];
    document.getElementById('aiTags').innerHTML =
      tags.map(t => `<span class="ai-tag">${t}</span>`).join('');

    state.aiAnalysis = { detected: tags, safe: true };
    if (state.selectedPlatforms.length > 0) updateHashtags();
  }, 2000);
}

// ─── PLATFORM SELECTION ─────────────────────────────
function onPlatformChange(checkbox) {
  const label = checkbox.closest('.platform-check');
  if (checkbox.checked) {
    label.classList.add('checked');
    if (!state.selectedPlatforms.includes(checkbox.value)) {
      state.selectedPlatforms.push(checkbox.value);
    }
  } else {
    label.classList.remove('checked');
    state.selectedPlatforms = state.selectedPlatforms.filter(p => p !== checkbox.value);
  }
  updateCaptions();
  updateHashtags();
  updatePhonePreview();
}

// ─── CAPTIONS ───────────────────────────────────────
function updateCaptions() {
  const container = document.getElementById('captionsContainer');

  if (state.selectedPlatforms.length === 0) {
    container.innerHTML = `
      <div class="caption-placeholder">
        <svg width="32" height="32" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24" style="margin:0 auto 0.5rem;color:var(--text-4)"><path d="M21 15a2 2 0 01-2 2H7l-4 4V5a2 2 0 012-2h14a2 2 0 012 2z"/></svg>
        <p>Select platforms above to generate AI captions.</p>
      </div>`;
    return;
  }

  container.innerHTML = state.selectedPlatforms.map(platform => {
    const cfg     = PLATFORMS[platform];
    const captions = SAMPLE_CAPTIONS[state.currentLang];
    const caption  = captions[platform] || captions.instagram;
    const count    = caption.length;
    const over     = count > cfg.charLimit;
    const dotColor = cfg.color;

    state.generatedCaptions[platform] = caption;

    return `
      <div class="caption-card" id="caption-${platform}">
        <div class="caption-platform-header">
          <span class="caption-platform-dot" style="background:${dotColor}"></span>
          ${cfg.name} &nbsp;·&nbsp; Max ${cfg.charLimit.toLocaleString()} chars
        </div>
        <textarea class="caption-textarea" id="caption-text-${platform}"
          oninput="updateCharCount('${platform}', this.value.length, ${cfg.charLimit}); state.generatedCaptions['${platform}']=this.value; updatePhonePreview();"
        >${caption}</textarea>
        <div class="caption-char ${over ? 'over' : ''}" id="char-${platform}">${count} / ${cfg.charLimit.toLocaleString()}</div>
      </div>`;
  }).join('');

  updatePhonePreview();
}

function updateCharCount(platform, count, limit) {
  const el = document.getElementById(`char-${platform}`);
  if (!el) return;
  el.textContent = `${count} / ${limit.toLocaleString()}`;
  el.className = 'caption-char' + (count > limit ? ' over' : '');
}

function setLanguage(lang, btn) {
  state.currentLang = lang;
  document.querySelectorAll('.lang-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  updateCaptions();
}

// ─── HASHTAGS ───────────────────────────────────────
function updateHashtags() {
  const el = document.getElementById('hashtagSection');
  const shuffled = [...SAMPLE_HASHTAGS].sort(() => Math.random() - 0.5).slice(0, 12);
  el.innerHTML = shuffled.map(tag =>
    `<span class="hashtag" onclick="toggleHashtag(this)">${tag}</span>`
  ).join('');
}

function toggleHashtag(el) {
  el.classList.toggle('selected');
  el.classList.toggle('deselected', !el.classList.contains('selected'));
}

// ─── SCHEDULE TOGGLE ────────────────────────────────
function toggleSchedule(show) {
  const fields = document.getElementById('scheduleFields');
  fields.classList.toggle('hidden', !show);
  if (show) {
    const d = new Date();
    d.setDate(d.getDate() + 1);
    document.getElementById('schedDate').value = d.toISOString().split('T')[0];
    document.getElementById('schedTime').value = '18:00';
  }
}

function applySuggestedTime() {
  document.getElementById('schedTime').value = '18:00';
  showToast('Suggested time applied: 6:00 PM IST', 'success');
}

// ─── PHONE PREVIEW ──────────────────────────────────
function switchPreview(platform, btn) {
  state.currentPreviewPlatform = platform;
  document.querySelectorAll('.prev-tab').forEach(b => b.classList.remove('active'));
  if (btn) btn.classList.add('active');
  updatePhonePreview();
}

function updatePhonePreview() {
  const screen   = document.getElementById('phoneScreen');
  if (!screen) return;
  const platform = state.currentPreviewPlatform;
  const cfg      = PLATFORMS[platform];
  const caption  = state.generatedCaptions[platform] || '';
  const imgSrc   = state.uploadedFile
    ? document.getElementById('uploadPreview')?.src
    : null;

  if (!imgSrc && !caption) {
    screen.innerHTML = `
      <div class="preview-placeholder">
        <div class="preview-placeholder-icon">
          <svg width="24" height="24" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24"><rect x="5" y="2" width="14" height="20" rx="2"/><line x1="12" y1="18" x2="12.01" y2="18"/></svg>
        </div>
        <p>Your post preview<br>will appear here.</p>
      </div>`;
    return;
  }

  const user = getLoggedInUser();
  const name = user ? (user.full_name || user.email || 'YourBrand') : 'YourBrand';
  const initial = name[0].toUpperCase();

  const selectedTags = Array.from(document.querySelectorAll('.hashtag.selected'))
    .map(el => el.textContent).join(' ');
  const hashtags = selectedTags || '#AutoSocialAI #NewPost';

  screen.innerHTML = `
    <div class="preview-post">
      <div class="preview-post-header">
        <div class="preview-avatar">${initial}</div>
        <div>
          <div class="preview-username">${name}</div>
          <div class="preview-platform-tag">Just now · ${cfg.name}</div>
        </div>
      </div>
      ${imgSrc ? `<img src="${imgSrc}" class="preview-img" alt="Post image">` : ''}
      ${caption ? `<div class="preview-caption-text">${caption.slice(0, 200)}${caption.length > 200 ? '…' : ''}</div>` : ''}
      <div class="preview-hashtags-text">${hashtags}</div>
    </div>`;
}

// ─── POST SUBMISSION ────────────────────────────────
function submitPost() {
  if (state.selectedPlatforms.length === 0) {
    showToast('Please select at least one platform.', 'error');
    return;
  }

  const contentType = state.contentType;
  if (contentType !== 'text' && !state.uploadedFile) {
    showToast('Please upload an image first.', 'error');
    return;
  }

  const token = localStorage.getItem('autosocial_token');
  if (!token) {
    showToast('Please sign in to publish posts.', 'error');
    showPage('login');
    return;
  }

  const mobile       = document.getElementById('mobileNum')?.value?.trim() || '';
  const scheduleRadio = document.querySelector('input[name="schedule"]:checked');
  const isScheduled  = scheduleRadio?.value === 'later';

  let scheduleText = 'Immediate';
  if (isScheduled) {
    const date = document.getElementById('schedDate')?.value || '';
    const time = document.getElementById('schedTime')?.value || '';
    if (date && time) scheduleText = `${date} at ${time} IST`;
  }

  // Populate & show success modal
  document.getElementById('modalPlatforms').textContent =
    state.selectedPlatforms.map(p => PLATFORMS[p].name).join(', ');
  document.getElementById('modalSchedule').textContent = scheduleText;
  document.getElementById('modalSMS').textContent = mobile || 'Not provided';
  document.getElementById('successModal').classList.remove('hidden');

  // Add to scheduled posts state (for calendar preview)
  if (isScheduled) {
    const date = document.getElementById('schedDate')?.value;
    if (date) {
      state.scheduledPosts.push({
        date,
        platforms: [...state.selectedPlatforms],
        caption: state.generatedCaptions[state.selectedPlatforms[0]] || '',
      });
    }
  }

  // Real API call (non-blocking)
  const formData = new FormData();

  // image is required by backend File(...) — only append if we have one
  if (state.uploadedFile) formData.append('image', state.uploadedFile);

  formData.append('platforms', JSON.stringify(state.selectedPlatforms));
  formData.append('language', state.currentLang);

  // Backend expects bool; FormData always sends strings — backend handles "true"/"false"
  formData.append('publish_now', isScheduled ? 'false' : 'true');
  formData.append('sms_on_success', 'true');

  if (mobile) formData.append('mobile_number', mobile);

  if (isScheduled) {
    const date = document.getElementById('schedDate')?.value || '';
    const time = document.getElementById('schedTime')?.value || '';
    if (date && time) formData.append('scheduled_at', new Date(date + 'T' + time + ':00').toISOString());
  }

  // Add captions as JSON (optional enrichment — backend generates its own via AI)
  if (Object.keys(state.generatedCaptions).length) {
    formData.append('custom_notes', JSON.stringify(state.generatedCaptions));
  }

  fetch('http://localhost:8000/api/v1/posts/create', {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}` },
    body: formData,
  }).catch(() => {}); // UI feedback already shown
}

function closeModal() {
  document.getElementById('successModal').classList.add('hidden');
  switchTab('dashboard');
}

// ─── CAMPAIGN BUILDER ───────────────────────────────
function toggleCampaignBuilder() {
  const builder = document.getElementById('campaignBuilder');
  const btn     = document.getElementById('campaignToggleBtn');
  const isHidden = builder.classList.contains('hidden');
  builder.classList.toggle('hidden', !isHidden);
  btn.textContent = isHidden ? '✕ Close' : '+ New campaign';
}

function generateCampaignSlots() {
  const name    = document.getElementById('campaignName')?.value?.trim() || 'Post';
  const start   = document.getElementById('campaignStart')?.value;
  const days    = parseInt(document.getElementById('campaignDays')?.value || '10', 10);
  const time    = document.getElementById('campaignTime')?.value || '18:00';
  const platforms = Array.from(document.querySelectorAll('input[name="cplatform"]:checked')).map(cb => cb.value);

  if (!start) { showToast('Please select a start date.', 'error'); return; }
  if (platforms.length === 0) { showToast('Please select at least one platform.', 'error'); return; }

  const list = document.getElementById('campaignPostsList');
  list.innerHTML = '';

  for (let i = 0; i < days; i++) {
    const d = new Date(start);
    d.setDate(d.getDate() + i);
    const dateStr = d.toISOString().split('T')[0];
    const row = document.createElement('div');
    row.className = 'campaign-post-row';
    row.innerHTML = `
      <div class="campaign-post-num">${i + 1}</div>
      <div class="campaign-post-title">${name} — Day ${i + 1}</div>
      <input type="date" class="input-field" value="${dateStr}" style="max-width:140px">
      <input type="time" class="input-field" value="${time}" style="max-width:110px">
      <div class="platform-tags">${platforms.map(p => `<span class="ptag ${p.slice(0,2)}">${p.charAt(0).toUpperCase()+p.slice(1,2)}</span>`).join('')}</div>
      <button class="btn-ghost btn-sm" onclick="this.closest('.campaign-post-row').remove()">✕</button>`;
    list.appendChild(row);

    // Track in state for calendar
    state.scheduledPosts.push({ date: dateStr, platforms });
  }

  document.getElementById('campaignActions').classList.remove('hidden');
  document.getElementById('campaignActions').style.display = 'flex';
}

function saveCampaign() {
  showToast('Campaign saved successfully!', 'success');
  renderCalendar();
}

function clearCampaign() {
  document.getElementById('campaignPostsList').innerHTML = '';
  document.getElementById('campaignActions').classList.add('hidden');
  state.scheduledPosts = [];
}

// ─── CALENDAR ───────────────────────────────────────
function changeCalendarMonth(delta) {
  state.calendarMonth += delta;
  if (state.calendarMonth > 11) { state.calendarMonth = 0;  state.calendarYear++; }
  if (state.calendarMonth < 0)  { state.calendarMonth = 11; state.calendarYear--; }
  renderCalendar();
}

function renderCalendar() {
  const grid = document.getElementById('calendarGrid');
  if (!grid) return;

  const monthNames = ['January','February','March','April','May','June',
                      'July','August','September','October','November','December'];
  const dayNames   = ['Sun','Mon','Tue','Wed','Thu','Fri','Sat'];

  document.getElementById('calendarTitle').textContent =
    `${monthNames[state.calendarMonth]} ${state.calendarYear}`;

  const firstDay = new Date(state.calendarYear, state.calendarMonth, 1).getDay();
  const daysInMonth = new Date(state.calendarYear, state.calendarMonth + 1, 0).getDate();
  const today = new Date();

  let html = dayNames.map(d => `<div class="cal-day-label">${d}</div>`).join('');

  for (let i = 0; i < firstDay; i++) html += `<div class="cal-day empty"></div>`;

  for (let d = 1; d <= daysInMonth; d++) {
    const dateStr = `${state.calendarYear}-${String(state.calendarMonth + 1).padStart(2,'0')}-${String(d).padStart(2,'0')}`;
    const postsOnDay = state.scheduledPosts.filter(p => p.date === dateStr);
    const isToday = (d === today.getDate() && state.calendarMonth === today.getMonth() && state.calendarYear === today.getFullYear());

    let dots = '';
    const seen = new Set();
    postsOnDay.forEach(p => {
      (p.platforms || []).forEach(pl => {
        if (!seen.has(pl)) {
          seen.add(pl);
          const cls = pl === 'instagram' ? 'insta' : pl === 'facebook' ? 'fb' : pl === 'linkedin' ? 'li' : 'tw';
          dots += `<span class="cal-post-dot ${cls}"></span>`;
        }
      });
    });

    html += `<div class="cal-day${isToday ? ' today' : ''}${postsOnDay.length ? ' has-post' : ''}" title="${postsOnDay.length ? postsOnDay.length + ' post(s)' : ''}">${d}${dots}</div>`;
  }

  grid.innerHTML = html;
}

// ─── HISTORY ────────────────────────────────────────
function renderHistory() {
  const container = document.getElementById('historyContainer');
  if (!container) return;

  const token = localStorage.getItem('autosocial_token');
  if (!token) {
    showEmptyHistory(container);
    return;
  }

  // Show loading state
  container.innerHTML = `<div class="empty-state" style="padding:2rem"><div class="ai-spinner" style="margin:0 auto"></div></div>`;

  fetch('http://localhost:8000/api/v1/posts/?limit=50', {
    headers: { Authorization: `Bearer ${token}` },
  })
  .then(r => { if (!r.ok) throw new Error(r.status); return r.json(); })
  .then(data => {
    const posts = data.posts || [];
    if (posts.length === 0) { showEmptyHistory(container); return; }
    // Cache for filtering
    window._historyPosts = posts;
    renderHistoryTable(container, posts);
  })
  .catch(() => {
    // Fall back to localStorage cache
    const posts = getPostsFromStorage();
    if (posts.length === 0) { showEmptyHistory(container); return; }
    window._historyPosts = posts;
    renderHistoryTable(container, posts);
  });
}

function showEmptyHistory(container) {
  container.innerHTML = `
    <div class="empty-state" style="background:var(--bg-2);border:1px solid var(--border);border-radius:var(--radius-lg);padding:3rem">
      <div class="empty-state-icon"><svg width="24" height="24" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 3"/></svg></div>
      <h4>No posts yet</h4>
      <p>Your published and scheduled posts will appear here after you create your first post.</p>
      <button class="btn-primary btn-sm" onclick="switchTab('create')">Create first post</button>
    </div>`;
}

function renderHistoryTable(container, posts) {
  container.innerHTML = `
    <div class="history-table-wrap">
      <table class="history-table">
        <thead>
          <tr><th>Post</th><th>Platforms</th><th>Status</th><th>Scheduled / Published</th></tr>
        </thead>
        <tbody>
          ${posts.map(p => {
            const platforms = Array.isArray(p.platforms) ? p.platforms : [];
            const status    = p.status || 'scheduled';
            const badgeCls  = status === 'published' ? 'badge-green' : status === 'failed' ? 'badge-red' : 'badge-amber';
            const dateStr   = p.scheduled_at ? new Date(p.scheduled_at).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' }) : (p.created_at ? new Date(p.created_at).toLocaleDateString('en-IN') : '—');
            const thumb     = p.image_url ? `<img src="${p.image_url}" style="width:34px;height:34px;object-fit:cover;border-radius:6px;flex-shrink:0" alt="">` : `<div class="post-thumb">📸</div>`;
            return `
              <tr>
                <td><div class="post-cell">${thumb}<span>Post #${p.id}</span></div></td>
                <td><div class="platform-tags">${platforms.map(pl => `<span class="ptag ${pl.slice(0,2)}">${pl.charAt(0).toUpperCase()+pl.slice(1,2)}</span>`).join('')}</div></td>
                <td><span class="badge ${badgeCls}">${status}</span></td>
                <td style="font-size:0.82rem;color:var(--text-3)">${dateStr}</td>
              </tr>`;
          }).join('')}
        </tbody>
      </table>
    </div>`;
}

function filterHistory() {
  const platform = document.getElementById('filterPlatform')?.value || '';
  const status   = document.getElementById('filterStatus')?.value   || '';
  const allPosts = window._historyPosts || getPostsFromStorage();

  const posts = allPosts
    .filter(p => !platform || (Array.isArray(p.platforms) ? p.platforms : []).includes(platform))
    .filter(p => !status   || p.status === status);

  const container = document.getElementById('historyContainer');
  if (!container) return;

  if (posts.length === 0) {
    container.innerHTML = `
      <div class="empty-state" style="background:var(--bg-2);border:1px solid var(--border);border-radius:var(--radius-lg);padding:3rem">
        <div class="empty-state-icon"><svg width="24" height="24" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 3"/></svg></div>
        <h4>No matching posts</h4>
        <p>Try adjusting your filters.</p>
      </div>`;
    return;
  }

  renderHistoryTable(container, posts);
}

function getPostsFromStorage() {
  // Returns posts for the current logged-in user only
  const user = getLoggedInUser();
  if (!user) return [];
  try {
    const all = JSON.parse(localStorage.getItem('autosocial_posts') || '{}');
    return all[user.user_id || user.email] || [];
  } catch { return []; }
}

// ─── DASHBOARD ──────────────────────────────────────
function loadDashboard() {
  updateGreeting();
  updateDashboardStats();
  updateConnectedPlatforms();

  // Try to load from API
  const token = localStorage.getItem('autosocial_token');
  if (!token) return;

  // Route: GET /api/v1/posts/dashboard/summary  (declared before /{post_id} in posts.py)
  fetch('http://localhost:8000/api/v1/posts/dashboard/summary', {
    headers: { Authorization: `Bearer ${token}` },
  })
  .then(r => { if (!r.ok) throw new Error(r.status); return r.json(); })
  .then(data => {
    if (data.total_posts !== undefined) document.getElementById('statTotalPosts').textContent = data.total_posts;
    if (data.scheduled   !== undefined) document.getElementById('statScheduled').textContent  = data.scheduled;
    if (data.failed      !== undefined) document.getElementById('statFailed').textContent     = data.failed;
    if (data.success_rate !== undefined) document.getElementById('statEngagement').textContent = data.success_rate + '%';

    const subScheduled = document.getElementById('statScheduledSub');
    const subFailed    = document.getElementById('statFailedSub');
    if (subScheduled) subScheduled.textContent = data.scheduled > 0 ? `${data.scheduled} upcoming` : 'No upcoming posts';
    if (subFailed)    subFailed.textContent    = data.failed    > 0 ? `${data.failed} to retry`   : 'None to retry';
  })
  .catch(() => {/* backend not running — local state already shown */});
}

function updateGreeting() {
  const user = getLoggedInUser();
  const name = user ? (user.full_name || user.email || 'there').split(' ')[0] : 'there';
  const h    = new Date().getHours();
  const gr   = h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening';
  const greetEl = document.getElementById('dashGreeting');
  const subEl   = document.getElementById('dashSubtitle');
  if (greetEl) greetEl.textContent = `${gr}, ${name} 👋`;
  if (subEl)   subEl.textContent   = `Here's your social media overview for today.`;
}

function updateConnectedPlatforms() {
  // Only update nav user elements — platform connection status comes from API
  const user    = getLoggedInUser();
  if (!user) return;
  const nameEl   = document.getElementById('navUserName');
  const avatarEl = document.getElementById('navAvatar');
  const sNameEl  = document.getElementById('settingsName');
  const sEmailEl = document.getElementById('settingsEmail');

  const displayName = user.full_name || user.email || 'User';
  if (nameEl)   nameEl.textContent   = displayName.split(' ')[0];
  if (avatarEl) avatarEl.textContent = displayName[0].toUpperCase();
  if (sNameEl)  sNameEl.textContent  = displayName;
  if (sEmailEl) sEmailEl.textContent = user.email || '—';
}

function updateDashboardStats() {
  // Show zeroes (not demo data) until API responds
  const posts = getPostsFromStorage();
  const scheduled = posts.filter(p => p.status === 'scheduled').length;
  const failed    = posts.filter(p => p.status === 'failed').length;

  const totalEl = document.getElementById('statTotalPosts');
  const schedEl = document.getElementById('statScheduled');
  const failEl  = document.getElementById('statFailed');
  const engEl   = document.getElementById('statEngagement');

  if (totalEl) totalEl.textContent = posts.length || '0';
  if (schedEl) schedEl.textContent = scheduled || '0';
  if (failEl)  failEl.textContent  = failed    || '0';
  if (engEl)   engEl.textContent   = posts.length ? '—' : '0%';
}

// ─── TOAST NOTIFICATIONS ─────────────────────────────
function showToast(message, type = 'info') {
  const container = document.getElementById('toastContainer');
  const toast = document.createElement('div');
  toast.className = `toast ${type}`;

  const icons = {
    success: `<svg width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24"><polyline points="20 6 9 17 4 12"/></svg>`,
    error:   `<svg width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>`,
    warning: `<svg width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24"><path d="M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>`,
    info:    `<svg width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.5" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>`,
  };

  toast.innerHTML = `${icons[type] || icons.info} <span>${message}</span>`;
  container.appendChild(toast);
  setTimeout(() => toast.remove(), 3500);
}

// ─── AUTH ────────────────────────────────────────────
function saveAuthTokens(accessToken, refreshToken, userInfo) {
  localStorage.setItem('autosocial_token', accessToken);
  localStorage.setItem('autosocial_refresh_token', refreshToken);
  localStorage.setItem('autosocial_user', JSON.stringify(userInfo));
}

function getLoggedInUser() {
  try { return JSON.parse(localStorage.getItem('autosocial_user')); }
  catch { return null; }
}

function isLoggedIn() {
  return !!localStorage.getItem('autosocial_token');
}

function logout() {
  localStorage.removeItem('autosocial_token');
  localStorage.removeItem('autosocial_refresh_token');
  localStorage.removeItem('autosocial_user');
  showPage('login');
}

function updateNavUser() {
  const user = getLoggedInUser();
  if (!user) return;

  const displayName = user.full_name || user.email || 'User';

  // Nav bar
  const nameEl   = document.getElementById('navUserName');
  const avatarEl = document.getElementById('navAvatar');
  if (nameEl)   nameEl.textContent   = displayName.split(' ')[0];
  if (avatarEl) avatarEl.textContent = displayName[0].toUpperCase();

  // Greeting
  const h  = new Date().getHours();
  const gr = h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening';
  const greetEl = document.getElementById('dashGreeting');
  if (greetEl) greetEl.textContent = `${gr}, ${displayName.split(' ')[0]} 👋`;

  // Settings
  const sNameEl  = document.getElementById('settingsName');
  const sEmailEl = document.getElementById('settingsEmail');
  if (sNameEl)  sNameEl.textContent  = displayName;
  if (sEmailEl) sEmailEl.textContent = user.email || '—';

  // Pre-fill mobile if saved
  const phone = user.phone || '';
  const mobileEl   = document.getElementById('mobileNum');
  const settingsMobileEl = document.getElementById('settingsMobile');
  if (mobileEl && phone)        mobileEl.value = phone;
  if (settingsMobileEl && phone) settingsMobileEl.value = phone;
}

// ─── GOOGLE OAUTH CALLBACK ──────────────────────────
function handleOAuthCallback() {
  const params       = new URLSearchParams(window.location.search);
  const accessToken  = params.get('access_token');
  const refreshToken = params.get('refresh_token');
  const userId       = params.get('user_id');
  const email        = params.get('email');
  const fullName     = (params.get('full_name') || '').replace(/\+/g, ' ');

  if (accessToken) {
    saveAuthTokens(accessToken, refreshToken, { user_id: userId, email, full_name: fullName });
    window.history.replaceState({}, document.title, window.location.pathname);
    updateNavUser();
    showPage('dashboard');
    switchTab('dashboard');
    return true;
  }
  return false;
}

// ─── REGISTER ───────────────────────────────────────
async function handleRegister() {
  const fn = document.getElementById('regFirstName')?.value?.trim();
  const ln = document.getElementById('regLastName')?.value?.trim();
  const em = document.getElementById('regEmail')?.value?.trim();
  const pw = document.getElementById('regPassword')?.value;
  const ph = document.getElementById('regPhone')?.value?.trim();

  if (!fn || !em || !pw) {
    showToast('Please fill in all required fields.', 'error');
    return;
  }
  if (pw.length < 8) {
    showToast('Password must be at least 8 characters.', 'error');
    return;
  }

  const btn = document.getElementById('registerBtn');
  if (btn) { btn.textContent = 'Creating account…'; btn.disabled = true; }

  try {
    const res = await fetch('http://localhost:8000/api/v1/auth/register', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ first_name: fn, last_name: ln || '', email: em, password: pw, phone: ph || null }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Registration failed');

    saveAuthTokens(data.access_token, data.refresh_token, {
      user_id: data.user_id, email: data.email, full_name: data.full_name, phone: ph,
    });
    updateNavUser();
    showToast('Account created! Welcome 🎉', 'success');
    showPage('dashboard');
    switchTab('dashboard');
  } catch (err) {
    showToast('Registration failed: ' + err.message, 'error');
    if (btn) { btn.textContent = 'Create account'; btn.disabled = false; }
  }
}

// ─── LOGIN ──────────────────────────────────────────
async function handleLogin() {
  const em = document.getElementById('loginEmail')?.value?.trim();
  const pw = document.getElementById('loginPassword')?.value;

  if (!em || !pw) {
    showToast('Please enter your email and password.', 'error');
    return;
  }

  const btn = document.getElementById('loginBtn');
  if (btn) { btn.textContent = 'Signing in…'; btn.disabled = true; }

  try {
    const fd = new FormData();
    fd.append('username', em);
    fd.append('password', pw);

    const res  = await fetch('http://localhost:8000/api/v1/auth/login', { method: 'POST', body: fd });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || 'Login failed');

    saveAuthTokens(data.access_token, data.refresh_token, {
      user_id: data.user_id, email: data.email, full_name: data.full_name,
    });
    updateNavUser();
    showToast('Welcome back!', 'success');
    showPage('dashboard');
    switchTab('dashboard');
  } catch (err) {
    showToast('Sign in failed: ' + err.message, 'error');
    if (btn) { btn.textContent = 'Sign in'; btn.disabled = false; }
  }
}

// ─── KEYBOARD SHORTCUTS ─────────────────────────────
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') {
    const modal = document.getElementById('successModal');
    if (modal && !modal.classList.contains('hidden')) closeModal();
    closeMobileNav();
  }
});

// ─── INIT ───────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  // Default schedule date = tomorrow
  const tomorrow = new Date();
  tomorrow.setDate(tomorrow.getDate() + 1);
  const dateInput = document.getElementById('schedDate');
  if (dateInput) dateInput.value = tomorrow.toISOString().split('T')[0];

  // Handle Google OAuth redirect
  if (handleOAuthCallback()) return;

  // If already authenticated, go straight to dashboard
  if (isLoggedIn()) {
    updateNavUser();
    showPage('dashboard');
    switchTab('dashboard');
    return;
  }

  // Default: show landing page
  showPage('landing');
});
