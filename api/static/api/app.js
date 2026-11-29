(() => {
  'use strict';
  const API = '/api/';
  const TOKEN_KEY = 'nanrah_django_token';
  const CART_KEY = 'nanrah_django_cart';
  const $ = (s, root = document) => root.querySelector(s);
  const $$ = (s, root = document) => [...root.querySelectorAll(s)];
  const fa = new Intl.NumberFormat('fa-IR');
  const roleNames = { customer: 'مشتری', merchant: 'فروشنده', courier: 'پیک', admin: 'مدیریت' };
  const slotNames = { immediate: 'فوری', morning: 'صبح', lunch: 'ظهر', dinner: 'شام' };
  const statusNames = { new: 'در انتظار پذیرش فروشنده', accepted: 'تأیید فروشنده', preparing: 'در حال آماده‌سازی', ready: 'آماده تحویل به پیک', courier_accepted: 'پیک پذیرفت', picked_up: 'تحویل پیک شد', delivered: 'تحویل شد', cancelled: 'لغو شد' };
  let token = localStorage.getItem(TOKEN_KEY) || '';
  let currentUser = null;
  let bootstrap = {};
  let cart = loadCart();
  let pageSearch = '';

  function loadCart() { try { return JSON.parse(localStorage.getItem(CART_KEY) || '[]'); } catch { return []; } }
  function saveCart() { localStorage.setItem(CART_KEY, JSON.stringify(cart)); }
  function localToday() { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`; }
  function dateForSlot(slot) {
    const d = new Date();
    const startHour = ({ morning: 7, lunch: 12, dinner: 18 })[slot] || 0;
    if (slot !== 'immediate' && d.getHours() >= startHour) d.setDate(d.getDate() + 1);
    return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
  }
  function money(v) { return fa.format(Math.round(Number(v) || 0)) + ' تومان'; }
  function num(v) { return fa.format(Number(v) || 0); }
  function esc(v) { return String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c])); }
  function toast(message, error = false) {
    const node = document.createElement('div'); node.className = 'toast' + (error ? ' error' : ''); node.textContent = message;
    $('#toastHost').appendChild(node); setTimeout(() => node.remove(), 3500);
  }
  async function api(path, options = {}) {
    const headers = { 'Content-Type': 'application/json', ...(options.headers || {}) };
    if (token) headers.Authorization = `Token ${token}`;
    const response = await fetch(API + path.replace(/^\//, ''), { ...options, headers });
    const raw = await response.text(); let data = null;
    try { data = raw ? JSON.parse(raw) : null; } catch { data = raw; }
    if (!response.ok) {
      if (response.status === 401) { logout(false); }
      const detail = data?.detail || data?.non_field_errors?.[0] || (typeof data === 'string' ? data : JSON.stringify(data));
      throw new Error(detail || `خطای سرور (${response.status})`);
    }
    return data;
  }
  function rows(data) { return Array.isArray(data) ? data : (data?.results || []); }
  function dateLabel(value) { if (!value) return '—'; try { return new Intl.DateTimeFormat('fa-IR', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value)); } catch { return value; } }
  function payLabel(method) { return ({ cash: 'نقدی در محل', pos: 'کارت‌خوان پیک', transfer: 'کارت‌به‌کارت' })[method] || method; }
  function statusClass(status) { return ['delivered', 'approved'].includes(status) ? 'delivered' : ['cancelled', 'rejected'].includes(status) ? 'cancelled' : ['new', 'ready'].includes(status) ? 'new' : 'pending'; }
  function statusPill(status, label) { return `<span class="status ${statusClass(status)}">${esc(label || statusNames[status] || status)}</span>`; }
  function productMode(mode) { return mode === 'owned' ? '<span class="pill">عرض اختصاصی نان‌راه</span>' : '<span class="pill gray">فروشنده همکار</span>'; }
  function metric(label, value, icon, foot = '') { return `<article class="metric-card"><div class="metric-top"><span>${label}</span><span class="metric-icon">${icon}</span></div><div class="metric-value">${value}</div><div class="metric-foot">${foot}</div></article>`; }
  function heading(kicker, title, desc, actions = '') { return `<div class="page-heading"><div><span class="eyebrow">${kicker}</span><h2>${title}</h2><p>${desc}</p></div><div class="heading-actions">${actions}</div></div>`; }
  function empty(title, desc) { return `<div class="empty-state"><b>${title}</b>${desc}</div>`; }

  function setLoginError(message) { $('#loginError').textContent = message || ''; }
  function showLogin() { $('#appView').classList.add('hidden'); $('#loginView').classList.remove('hidden'); }
  function showApp() { $('#loginView').classList.add('hidden'); $('#appView').classList.remove('hidden'); }

  async function doLogin(mobile, role, otp) {
    setLoginError('');
    $('#loginButton').disabled = true; $('#loginButton').textContent = 'در حال ورود…';
    try {
      const result = await api('auth/login/', { method: 'POST', headers: {}, body: JSON.stringify({ mobile, role, otp }) });
      token = result.token; localStorage.setItem(TOKEN_KEY, token); currentUser = result.user;
      await loadBootstrap(); showApp(); updateHeader(); await render();
    } catch (err) { setLoginError(err.message); }
    finally { $('#loginButton').disabled = false; $('#loginButton').innerHTML = 'ورود به پنل <span>←</span>'; }
  }
  async function loadBootstrap() {
    bootstrap = await api('bootstrap/');
    currentUser = bootstrap.user;
    if (currentUser.role === 'customer') {
      bootstrap.products = rows(await api('products/'));
      bootstrap.addresses = rows(await api('addresses/'));
    }
    if (currentUser.role === 'merchant') bootstrap.products = rows(await api('products/'));
    if (currentUser.role === 'admin') {
      bootstrap.orders = rows(await api('orders/'));
      bootstrap.couriers = rows(await api('couriers/'));
      bootstrap.settlements = rows(await api('settlements/'));
      bootstrap.finance = await api('finance/summary/');
    }
  }
  function updateHeader() {
    $('#userName').textContent = currentUser.full_name || currentUser.mobile;
    $('#userRole').textContent = roleNames[currentUser.role] || currentUser.role;
    $('#userAvatar').textContent = (currentUser.full_name || 'ن').slice(0, 1);
    $('#roleCaption').textContent = `فضای کاری ${roleNames[currentUser.role]}`;
  }
  function navItems() {
    const role = currentUser.role;
    const map = {
      customer: [['home', 'فروشگاه نان', '⌂'], ['cart', 'سبد خرید', '▣'], ['addresses', 'نشانی‌های من', '⌖'], ['orders', 'سفارش‌های من', '▤'], ['subscriptions', 'اشتراک‌های من', '◷']],
      merchant: [['home', 'کسب‌وکار من', '▦'], ['orders', 'سفارش‌های دریافتی', '▤'], ['products', 'محصولات و قیمت‌ها', '◈']],
      courier: [['home', 'داشبورد پیک', '⌂'], ['jobs', 'مأموریت‌های من', '➤'], ['shifts', 'برنامه و شیفت‌ها', '◷'], ['profile', 'پروفایل و کارت‌خوان', '♙']],
      admin: [['home', 'نمای کلی مدیریت', '▦'], ['orders', 'مدیریت سفارش‌ها', '▤'], ['products', 'محصولات و بهای نان', '◈'], ['couriers', 'تأیید و مدیریت پیک‌ها', '♙'], ['finance', 'حسابداری و سود', '◫'], ['settlements', 'تسویه‌ها', '↔'], ['settings', 'تنظیمات مالی', '⚙']]
    };
    return map[role] || map.customer;
  }
  function renderNav() {
    const current = location.hash.replace('#', '') || 'home';
    $('#sideNav').innerHTML = navItems().map(([key, label, icon]) => `<a class="nav-link ${current === key ? 'active' : ''}" href="#${key}"><span class="nav-icon">${icon}</span>${label}${key === 'cart' && cart.length ? `<span class="pill">${num(cart.reduce((s,x)=>s+x.quantity,0))}</span>` : ''}</a>`).join('');
  }
  function updateTitle(title, crumb = title) { $('#pageTitle').textContent = title; $('#breadcrumb').textContent = `نان‌راه / ${crumb}`; }
  async function render() {
    if (!currentUser) return;
    const route = location.hash.replace('#', '') || 'home';
    renderNav();
    const allowed = navItems().map(x => x[0]);
    const page = allowed.includes(route) ? route : 'home';
    $('#pageContent').innerHTML = '<div class="loading-state">در حال دریافت اطلاعات…</div>';
    try {
      const renderer = {
        customer: { home: renderCustomerHome, cart: renderCart, addresses: renderAddresses, orders: renderCustomerOrders, subscriptions: renderSubscriptions },
        merchant: { home: renderMerchantHome, orders: renderMerchantOrders, products: renderMerchantProducts },
        courier: { home: renderCourierHome, jobs: renderCourierJobs, shifts: renderCourierShifts, profile: renderCourierProfile },
        admin: { home: renderAdminHome, orders: renderAdminOrders, products: renderAdminProducts, couriers: renderAdminCouriers, finance: renderAdminFinance, settlements: renderAdminSettlements, settings: renderAdminSettings }
      }[currentUser.role];
      await renderer[page]();
    } catch (err) {
      $('#pageContent').innerHTML = `<div class="notice error">${esc(err.message)}</div>`;
    }
  }

  // -------------------- CUSTOMER --------------------
  async function renderCustomerHome() {
    const products = bootstrap.products || rows(await api('products/'));
    const cats = [...new Set(products.map(p => p.category))];
    const filtered = products.filter(p => !pageSearch || `${p.name} ${p.category} ${p.merchant_name}`.toLowerCase().includes(pageSearch.toLowerCase()));
    updateTitle('سلام، نان تازه آماده است', 'فروشگاه');
    $('#pageContent').innerHTML = `${heading('فروشگاه نان', 'انتخاب نان تازه', 'نانوایی یا محصول موردنظرت را انتخاب کن؛ سفارش هر بار از یک فروشنده ثبت می‌شود.', `<a href="#orders" class="btn btn-outline">سفارش‌های من</a><a href="#cart" class="btn btn-primary">سبد خرید (${num(cart.reduce((s,x)=>s+x.quantity,0))})</a>`)}
      <section class="panel"><div class="panel-header"><div><h3>پیدا کردن نان دلخواه</h3><p>جست‌وجو بر اساس نام نان، دسته یا فروشنده</p></div><span class="pill">${num(products.length)} محصول فعال</span></div><div class="field-grid"><div class="field"><input id="productSearch" class="text-input" placeholder="مثلاً سنگک، تست، نانوایی بهار…" value="${esc(pageSearch)}"></div><div class="field"><select id="categoryFilter" class="text-input"><option value="">همه دسته‌ها</option>${cats.map(c=>`<option value="${esc(c)}">${esc(c)}</option>`).join('')}</select></div></div></section>
      <div id="productGrid" class="product-grid">${filtered.map(productCard).join('') || empty('محصولی پیدا نشد','عبارت جست‌وجو را تغییر بده.')}</div>`;
    $('#categoryFilter').value = '';
  }
  function productCard(p) {
    const exists = cart.find(x => x.product_id === p.id);
    return `<article class="product-card"><div class="product-image"><img src="${esc(p.image_url || '')}" alt="${esc(p.name)}" loading="lazy" onerror="this.style.display='none'"><span class="mode-pill">${p.sales_mode === 'owned' ? 'نان‌راه' : 'فروشنده همکار'}</span></div><div class="product-info"><div class="product-meta">${esc(p.category)} · ${esc(p.merchant_name)} · ${esc(p.weight_label || p.unit)}</div><h3>${esc(p.name)}</h3><p>${esc(p.description || 'پخت تازه و آماده سفارش')}</p><div class="product-bottom"><b class="price">${money(p.price)}</b><button class="btn ${exists ? 'btn-soft' : 'btn-primary'} btn-small" data-add-product="${p.id}">${exists ? 'افزودن بیشتر' : 'افزودن به سبد'} ＋</button></div></div></article>`;
  }
  function addProduct(id) {
    const p = bootstrap.products.find(x => x.id === Number(id)); if (!p) return;
    const currentMerchant = cart[0]?.merchant_id;
    if (currentMerchant && Number(currentMerchant) !== Number(p.merchant)) { toast('برای ثبت سفارش از فروشنده دیگر، ابتدا سبد فعلی را خالی کن.', true); return; }
    const existing = cart.find(x => x.product_id === p.id);
    if (existing) existing.quantity += 1;
    else cart.push({ product_id: p.id, merchant_id: p.merchant, name: p.name, price: Number(p.price), image_url: p.image_url, quantity: 1 });
    saveCart(); toast(`${p.name} به سبد اضافه شد.`); render();
  }
  async function renderCart() {
    updateTitle('سبد خرید', 'خرید');
    if (!cart.length) { $('#pageContent').innerHTML = `${heading('سبد خرید', 'سبد خریدت خالی است', 'از بین نان‌های تازه انتخاب کن.', '<a href="#home" class="btn btn-primary">رفتن به فروشگاه</a>')}${empty('هنوز محصولی اضافه نکرده‌ای','انتخاب نان از فروشگاه در همین پنل انجام می‌شود.')}`; return; }
    const subtotal = cart.reduce((s,x)=>s+x.price*x.quantity,0);
    const addresses = rows(await api('addresses/'));
    const accounts = rows(bootstrap.payment_accounts || await api('payment-accounts/'));
    $('#pageContent').innerHTML = `${heading('سبد خرید', 'بررسی و تکمیل سفارش', 'تعداد، نشانی، بازه دریافت و روش پرداخت را انتخاب کن.')}
      <div class="grid-2"><section class="panel"><div class="panel-header"><h3>اقلام سفارش</h3><button class="btn btn-outline btn-small" id="clearCart">خالی کردن سبد</button></div>
      ${cart.map(x=>`<div class="order-card"><div class="order-head"><div><b>${esc(x.name)}</b><small>${money(x.price)} · ${esc(x.quantity)} عدد</small></div><b>${money(x.price*x.quantity)}</b></div><div class="order-actions"><button class="btn btn-outline btn-small" data-cart-minus="${x.product_id}">−</button><span>${num(x.quantity)}</span><button class="btn btn-outline btn-small" data-cart-plus="${x.product_id}">＋</button><button class="btn btn-danger btn-small" data-cart-remove="${x.product_id}">حذف</button></div></div>`).join('')}
      </section><aside class="panel"><h3 class="section-title">زمان و نشانی تحویل</h3><div class="field"><label>نشانی دریافت</label><select id="checkoutAddress">${addresses.map(a=>`<option value="${a.id}" ${a.is_default?'selected':''}>${esc(a.title)} · ${esc(a.city)}</option>`).join('')}</select></div><div class="field" style="margin-top:12px"><label>زمان دریافت</label><select id="deliveryType"><option value="immediate">فوری</option><option value="morning">صبح</option><option value="lunch" selected>ظهر</option><option value="dinner">شام</option></select></div><div class="field" id="scheduledDateField" style="margin-top:12px"><label>تاریخ تحویل</label><input id="deliveryDate" type="date" min="${localToday()}" value="${dateForSlot('lunch')}"></div><div class="field" style="margin-top:12px"><label>روش پرداخت</label><select id="paymentMethod"><option value="cash">نقدی در محل (پیش‌فرض)</option><option value="pos">کارت‌خوان پیک</option><option value="transfer">کارت‌به‌کارت</option></select></div><div class="field hidden" id="paymentAccountField" style="margin-top:12px"><label>بانک مقصد</label><select id="paymentAccount">${accounts.map(a=>`<option value="${a.id}">${esc(a.bank_name)} · ${esc(a.card_masked)}</option>`).join('')}</select></div><div class="notice" id="paymentHint">در پرداخت نقدی، مبلغ کامل سفارش هنگام تحویل به پیک پرداخت می‌شود.</div><div class="field"><label>توضیح برای فروشنده یا پیک (اختیاری)</label><textarea id="customerNote" placeholder="مثلاً لطفاً با نگهبانی تماس بگیرید…"></textarea></div><div class="summary-list" style="margin-top:16px"><div class="summary-row"><span>جمع نان</span><b>${money(subtotal)}</b></div><div class="summary-row"><span>کرایه و خدمات</span><span>طبق نرخ زمان‌بندی</span></div><div class="summary-row total"><span>مبلغ نهایی</span><b>پس از ثبت محاسبه می‌شود</b></div></div><label style="display:flex;gap:8px;align-items:center;font-size:10px;margin:15px 0"><input type="checkbox" id="confirmOrder"> مبلغ نهایی و نشانی را تأیید می‌کنم.</label><button class="btn btn-primary" id="placeOrder" style="width:100%">ثبت سفارش</button></aside></div>`;
    $('#deliveryType').addEventListener('change', () => {
      const slot = $('#deliveryType').value;
      const immediate = slot === 'immediate';
      $('#scheduledDateField').classList.toggle('hidden', immediate);
      if (!immediate) {
        const dateInput = $('#deliveryDate');
        const safeDefault = dateForSlot(slot);
        if (!dateInput.value || dateInput.value < safeDefault) dateInput.value = safeDefault;
      }
    });
    $('#paymentMethod').addEventListener('change', () => {
      const transfer = $('#paymentMethod').value === 'transfer'; $('#paymentAccountField').classList.toggle('hidden', !transfer);
      $('#paymentHint').textContent = transfer ? 'حساب مقصد و شماره کارت ماسک‌شده در تأیید سفارش و پنل پیک نمایش داده می‌شود. پرداخت پس از بررسی مدیریت تأیید می‌شود.' : $('#paymentMethod').value === 'pos' ? 'بانک کارت‌خوان از پروفایل پیک تخصیص‌یافته خوانده می‌شود و پیش از حرکت نمایش داده خواهد شد.' : 'در پرداخت نقدی، مبلغ کامل سفارش هنگام تحویل به پیک پرداخت می‌شود.';
    });
  }
  async function renderAddresses() {
    const addresses = rows(await api('addresses/')); bootstrap.addresses = addresses;
    updateTitle('نشانی‌های من', 'حساب مشتری');
    $('#pageContent').innerHTML = `${heading('آدرس‌های تحویل', 'چند نشانی، یک حساب', 'برای خانه، محل کار یا هر مقصد دیگری نشانی جداگانه ثبت کن.', '<button class="btn btn-primary" id="addAddress">＋ افزودن نشانی</button>')}
      ${addresses.map(a=>`<article class="address-card"><span class="address-pin">⌖</span><div><b>${esc(a.title)} ${a.is_default?'<span class="pill">پیش‌فرض</span>':''}</b><p>${esc(a.city)}، ${esc(a.address_line)}<br>${esc(a.details)}</p><div class="table-actions">${!a.is_default?`<button class="btn btn-soft btn-small" data-default-address="${a.id}">انتخاب به‌عنوان پیش‌فرض</button>`:''}<button class="btn btn-danger btn-small" data-delete-address="${a.id}">حذف</button></div></div></article>`).join('') || empty('هنوز نشانی ثبت نکرده‌ای','با افزودن یک نشانی می‌توانی سفارش را تکمیل کنی.')}`;
  }
  async function renderCustomerOrders() {
    const orders = rows(await api('orders/'));
    updateTitle('سفارش‌های من', 'خرید');
    $('#pageContent').innerHTML = `${heading('پیگیری خرید', 'سفارش‌های من', 'از پذیرش فروشنده تا تحویل سفارش را دنبال کن.', '<a href="#home" class="btn btn-primary">سفارش جدید</a>')}
      <div class="order-list">${orders.map(orderCard).join('') || empty('هنوز سفارشی ثبت نشده','بعد از ثبت اولین سفارش، وضعیت آن در اینجا نمایش داده می‌شود.')}</div>`;
  }
  async function renderSubscriptions() {
    const subscriptions = rows(await api('subscriptions/'));
    const addresses = rows(await api('addresses/'));
    const products = bootstrap.products || rows(await api('products/'));
    updateTitle('اشتراک‌های من', 'خرید');
    $('#pageContent').innerHTML = `${heading('تحویل تکرارشونده', 'اشتراک نان هفتگی', 'روزها و بازه زمانی دلخواهت را ثبت کن. تولید سفارش‌های دوره‌ای خودکار به سرویس زمان‌بندی متصل می‌شود.')}
      <section class="panel"><h3 class="section-title">ساخت اشتراک</h3><form id="subscriptionForm" class="form-stack"><div class="field-grid"><div class="field"><label>محصول</label><select name="product" required>${products.map(p=>`<option value="${p.id}">${esc(p.name)} · ${esc(p.merchant_name)}</option>`).join('')}</select></div><div class="field"><label>نشانی</label><select name="address" required>${addresses.map(a=>`<option value="${a.id}">${esc(a.title)} - ${esc(a.city)}</option>`).join('')}</select></div><div class="field"><label>تعداد در هر نوبت</label><input name="quantity" type="number" min="1" max="30" value="1" required></div><div class="field"><label>بازه تحویل</label><select name="slot"><option value="morning">صبح</option><option value="lunch">ظهر</option><option value="dinner">شام</option></select></div></div><div class="field"><label>روزهای تحویل</label><div class="radio-row">${[['saturday','شنبه'],['sunday','یکشنبه'],['monday','دوشنبه'],['tuesday','سه‌شنبه'],['wednesday','چهارشنبه'],['thursday','پنجشنبه'],['friday','جمعه']].map(([v,l])=>`<label class="radio-option"><input type="checkbox" name="days" value="${v}"> ${l}</label>`).join('')}</div></div><button class="btn btn-primary" type="submit">ثبت اشتراک</button></form><div class="notice warn">در این نسخه اشتراک ذخیره و قابل مدیریت است؛ ایجاد خودکار سفارش در زمان‌های آینده نیازمند فعال‌سازی Celery و زمان‌بند عملیاتی است.</div></section>
      <section class="panel"><div class="panel-header"><h3>اشتراک‌های ثبت‌شده</h3><span class="pill">${num(subscriptions.length)} مورد</span></div>${subscriptions.map(s=>`<article class="order-card"><div class="order-head"><div><b>${esc(s.product_name)}</b><small>تعداد ${num(s.quantity)} · ${esc(s.address_label)}</small></div>${statusPill(s.status, s.status==='active'?'فعال':'متوقف')}</div><div class="order-facts"><span class="fact">${(s.days||[]).map(dayFa).join('، ')}</span><span class="fact">${slotNames[s.slot]||s.slot}</span><span class="fact">شروع از ${esc(s.starts_on)}</span></div><div class="order-actions"><button class="btn btn-outline btn-small" data-toggle-subscription="${s.id}" data-next-status="${s.status==='active'?'paused':'active'}">${s.status==='active'?'توقف':'فعال‌سازی'}</button></div></article>`).join('') || empty('اشتراکی ثبت نشده','فرم بالا را برای ساخت اشتراک تکمیل کن.')}</section>`;
  }
  function dayFa(d) { return ({saturday:'شنبه',sunday:'یکشنبه',monday:'دوشنبه',tuesday:'سه‌شنبه',wednesday:'چهارشنبه',thursday:'پنجشنبه',friday:'جمعه'})[d] || d; }
  function orderCard(o, admin = false) {
    const bankText = o.payment_method === 'pos' ? `بانک کارت‌خوان پیک: ${o.courier_pos_bank_snapshot || 'پس از تخصیص'}` : o.payment_method === 'transfer' ? `بانک مقصد: ${o.payment_bank_snapshot || '—'}` : 'پرداخت نقدی در محل';
    return `<article class="order-card"><div class="order-head"><div><b>${esc(o.code)} · ${esc(o.merchant_name || '')}</b><small>${dateLabel(o.created_at)} · ${esc(o.customer_name || '')}</small></div>${statusPill(o.status, o.status_label || statusNames[o.status])}</div><div class="order-facts"><span class="fact">${esc(o.delivery_label || slotNames[o.delivery_type])}</span><span class="fact">${esc(o.delivery_window || 'طبق بازه انتخابی')}</span><span class="fact">${payLabel(o.payment_method)}</span><span class="fact">${o.payment_status==='paid'?'پرداخت تأیید شد':'در انتظار تأیید پرداخت'}</span><span class="fact">${esc(bankText)}</span>${o.payment_reference?`<span class="fact">کد پیگیری: ${esc(o.payment_reference)}</span>`:''}${admin?`<span class="fact">پیک: ${esc(o.courier_name || 'تخصیص‌نیافته')}</span>`:''}</div><div class="order-facts"><span class="fact">نان: ${money(o.items_total)}</span><span class="fact">کرایه: ${money(o.delivery_fee)}</span><span class="fact">خدمات: ${money(o.service_fee)}</span><b class="price">جمع: ${money(o.grand_total)}</b></div><div class="summary-list">${(o.items||[]).map(i=>`<div class="summary-row"><span>${esc(i.name_snapshot)} × ${num(i.quantity)}</span><b>${money(i.line_total)}</b></div>`).join('')}</div>${o.courier_name?`<div class="notice">پیک: ${esc(o.courier_name)} · ${esc(o.address_snapshot)}</div>`:''}</article>`;
  }

  // -------------------- MERCHANT --------------------
  async function getOrders() { return rows(await api('orders/')); }
  async function renderMerchantHome() {
    const orders = await getOrders(); const fresh = orders.filter(o=>o.status==='new'); const active = orders.filter(o=>!['delivered','cancelled'].includes(o.status));
    updateTitle('داشبورد کسب‌وکار', 'کسب‌وکار');
    $('#pageContent').innerHTML = `${heading('مدیریت نانوایی', 'سلام، وقت پخت است', 'سفارش‌ها را تأیید کن، آماده‌سازی را ثبت کن و برای تحویل به پیک آماده نگه دار.')}
      <div class="metric-grid">${metric('سفارش جدید', num(fresh.length), '✦', 'در انتظار تصمیم شما')}${metric('سفارش فعال', num(active.length), '▤', 'در حال آماده‌سازی یا ارسال')}${metric('فروش تحویل‌شده', money(orders.filter(o=>o.status==='delivered').reduce((s,o)=>s+Number(o.items_total),0)), '◫', 'مجموع مبلغ اقلام')}${metric('تسویه در انتظار', money(orders.filter(o=>o.status==='delivered').reduce((s,o)=>s+Number(o.merchant_payable),0)), '↔', 'قبل از کسر تسویه‌های ثبت‌شده')}</div>
      <section class="panel"><div class="panel-header"><h3>آخرین سفارش‌ها</h3><a class="btn btn-outline btn-small" href="#orders">همه سفارش‌ها</a></div><div class="order-list">${orders.slice(0,4).map(o=>merchantOrderCard(o)).join('') || empty('هنوز سفارشی دریافت نشده','پس از ثبت مشتری در اینجا ظاهر می‌شود.')}</div></section>`;
  }
  async function renderMerchantOrders() {
    const orders = await getOrders(); updateTitle('سفارش‌های دریافتی', 'کسب‌وکار');
    $('#pageContent').innerHTML = `${heading('جریان سفارش', 'مدیریت سفارش‌ها', 'هر سفارش را مطابق مراحل عملیاتی پذیرش، آماده‌سازی و تحویل به پیک جلو ببر.')}
      <div class="order-list">${orders.map(merchantOrderCard).join('') || empty('سفارشی وجود ندارد','سفارش‌های جدید مشتریان در این بخش ظاهر می‌شوند.')}</div>`;
  }
  function merchantOrderCard(o) {
    let actions = '';
    if (o.status === 'new') actions = `<button class="btn btn-primary btn-small" data-order-action="accept" data-id="${o.id}">پذیرش سفارش</button><button class="btn btn-danger btn-small" data-order-action="reject" data-id="${o.id}">رد سفارش</button>`;
    if (o.status === 'accepted') actions = `<button class="btn btn-primary btn-small" data-order-action="prepare" data-id="${o.id}">شروع آماده‌سازی</button>`;
    if (o.status === 'preparing') actions = `<button class="btn btn-primary btn-small" data-order-action="ready" data-id="${o.id}">آماده تحویل به پیک</button>`;
    return `<article class="order-card"><div class="order-head"><div><b>${esc(o.code)} · ${esc(o.customer_name)}</b><small>${dateLabel(o.created_at)} · ${esc(o.customer_mobile || '')}</small></div>${statusPill(o.status, o.status_label)}</div><div class="order-facts"><span class="fact">${esc(o.delivery_label)}</span><span class="fact">${esc(o.delivery_window || 'زمان‌بندی‌شده')}</span><span class="fact">${payLabel(o.payment_method)}</span><span class="fact">${esc(o.address_snapshot)}</span></div>${(o.items||[]).map(i=>`<div class="summary-row"><span>${esc(i.name_snapshot)} × ${num(i.quantity)}</span><b>${money(i.line_total)}</b></div>`).join('')}<div class="order-facts"><b class="price">مبلغ کل: ${money(o.grand_total)}</b></div>${actions?`<div class="order-actions">${actions}</div>`:''}</article>`;
  }
  async function renderMerchantProducts() {
    const data = rows(await api('products/')); const own = bootstrap.merchant?.id;
    const products = own ? data.filter(p=>p.merchant===own) : data;
    updateTitle('محصولات و قیمت‌ها', 'کسب‌وکار');
    $('#pageContent').innerHTML = `${heading('فهرست محصول', 'محصولات شما', 'قیمت فروش و بهای تأمین محصولات بازارگاه را به‌روز نگه دار. بهای محصولات اختصاصی نان‌راه توسط مدیریت کنترل می‌شود.')}
      <section class="panel"><div class="table-wrap"><table><thead><tr><th>محصول</th><th>دسته</th><th>قیمت فروش</th><th>بهای تأمین</th><th>مدل فروش</th><th>ذخیره</th></tr></thead><tbody>${products.map(p=>`<tr><td>${esc(p.name)} ${p.is_available?'':'<span class="pill gray">غیرفعال</span>'}</td><td>${esc(p.category)}</td><td><input class="text-input" style="width:130px" id="price-${p.id}" type="number" min="0" value="${p.price}"></td><td><input class="text-input" style="width:130px" id="cost-${p.id}" type="number" min="0" value="${p.cost}" ${p.sales_mode==='owned'?'disabled title="فقط مدیریت می‌تواند بهای محصول اختصاصی را تغییر دهد"':''}></td><td>${p.sales_mode==='owned'?'اختصاصی نان‌راه':'بازارگاه'}</td><td><button class="btn btn-primary btn-small" data-save-product="${p.id}">ذخیره</button></td></tr>`).join('')}</tbody></table></div></section>`;
  }

  async function renderAdminProducts() {
    const products = rows(await api('products/'));
    updateTitle('محصولات و بهای نان', 'مدیریت');
    $('#pageContent').innerHTML = `${heading('کنترل کاتالوگ', 'قیمت، بهای تمام‌شده و کمیسیون', 'این داده‌ها مبنای snapshot سفارش و محاسبه سود هستند؛ تغییرات فقط روی سفارش‌های جدید اثر دارند. کمیسیون صفر به معنی استفاده از نرخ پیش‌فرض سامانه است.')}
      <section class="panel"><div class="table-wrap"><table><thead><tr><th>محصول / فروشنده</th><th>قیمت</th><th>بهای تمام‌شده</th><th>نوع فروش</th><th>کمیسیون٪</th><th>دسترسی</th><th></th></tr></thead><tbody>${products.map(p=>`<tr><td>${esc(p.name)}<br><small>${esc(p.merchant_name)}</small></td><td><input class="text-input" style="width:110px" id="admin-price-${p.id}" type="number" min="0" value="${p.price}"></td><td><input class="text-input" style="width:110px" id="admin-cost-${p.id}" type="number" min="0" value="${p.cost}"></td><td><select class="text-input" id="admin-mode-${p.id}"><option value="marketplace" ${p.sales_mode==='marketplace'?'selected':''}>بازارگاه</option><option value="owned" ${p.sales_mode==='owned'?'selected':''}>اختصاصی</option></select></td><td><input class="text-input" style="width:75px" id="admin-commission-${p.id}" type="number" min="0" max="50" step="0.1" value="${p.commission_rate}"></td><td><input id="admin-active-${p.id}" type="checkbox" ${p.is_available?'checked':''}></td><td><button class="btn btn-primary btn-small" data-admin-save-product="${p.id}">ذخیره</button></td></tr>`).join('')}</tbody></table></div></section>`;
  }

  // -------------------- COURIER --------------------
  async function courierProfile() { return await api('courier-profile/'); }
  async function renderCourierHome() {
    const profile = await courierProfile(); const orders = await getOrders();
    updateTitle('داشبورد پیک', 'ارسال و پیک');
    const active = orders.filter(o=>!['delivered','cancelled'].includes(o.status));
    $('#pageContent').innerHTML = `${heading('شبکه توزیع', 'شیفت آماده، تحویل مطمئن', 'نوع مأموریت‌ها را انتخاب کن و فقط سفارش‌هایی را دریافت کن که به تو تخصیص یافته‌اند.')}
      <div class="metric-grid">${metric('وضعیت همکاری', profile?.approval_status==='approved'?'تأیید شده':profile?.approval_status==='rejected'?'رد شده':'در انتظار', '♙', 'توسط مدیریت کنترل می‌شود')}${metric('مأموریت فعال', num(active.length), '➤', 'سفارش‌های تخصیص‌یافته')}${metric('بانک کارت‌خوان', esc(profile?.pos_bank_name || 'ثبت نشده'), '▣', 'به مشتری و مدیریت نمایش داده می‌شود')}${metric('تحویل تکمیل‌شده', num(orders.filter(o=>o.status==='delivered').length), '✓', 'در حساب کاربری شما')}</div>
      ${profile?.approval_status==='approved'?'':`<div class="notice warn">حساب پیک شما هنوز تأیید نشده است. تا زمان تأیید مدیریت، دریافت سفارش و ثبت شیفت غیرفعال می‌ماند.</div>`}
      <section class="panel"><div class="panel-header"><h3>مأموریت‌های اخیر</h3><a class="btn btn-outline btn-small" href="#jobs">مشاهده همه</a></div><div class="order-list">${orders.slice(0,3).map(o=>orderCard(o)).join('') || empty('مأموریتی به شما تخصیص داده نشده','پس از تخصیص توسط مدیریت در این بخش نمایش داده می‌شود.')}</div></section>`;
  }
  async function renderCourierJobs() {
    const profile = await courierProfile(); const orders = await getOrders();
    updateTitle('مأموریت‌های من', 'پیک');
    $('#pageContent').innerHTML = `${heading('ارسال سفارش', 'لیست مأموریت‌ها', 'زمان سفارش، نشانی، مبلغ دریافتی و بانک کارت‌خوان قبل از حرکت قابل مشاهده است.')}
      ${profile?.approval_status!=='approved'?'<div class="notice warn">پس از تأیید مدیریت، مأموریت‌ها فعال می‌شوند.</div>':''}
      <div class="order-list">${orders.map(courierOrderCard).join('') || empty('فعلاً مأموریتی نداری','مدیریت پس از آماده‌شدن سفارش توسط نانوایی، آن را به پیک تأییدشده تخصیص می‌دهد.')}</div>`;
  }
  function courierOrderCard(o) {
    let actions = '';
    if (o.status === 'ready') actions = `<button class="btn btn-primary btn-small" data-order-action="accept-job" data-id="${o.id}">پذیرش مأموریت</button>`;
    if (o.status === 'courier_accepted') actions = `<button class="btn btn-primary btn-small" data-order-action="pickup" data-id="${o.id}">دریافت از نانوایی</button>`;
    if (o.status === 'picked_up') actions = `<button class="btn btn-primary btn-small" data-order-action="deliver" data-id="${o.id}" data-payment-method="${o.payment_method}">ثبت تحویل به مشتری</button>`;
    if (o.payment_method === 'cash' && o.cash_collected && !o.cash_remitted) actions += `<button class="btn btn-amber btn-small" data-order-action="remit-cash" data-id="${o.id}">ثبت تحویل وجه نقد به شرکت</button>`;
    return `<article class="order-card"><div class="order-head"><div><b>${esc(o.code)} · ${esc(o.delivery_label)}</b><small>${esc(o.delivery_window || 'زمان‌بندی نشده')} · ${dateLabel(o.created_at)}</small></div>${statusPill(o.status, o.status_label)}</div><div class="order-facts"><span class="fact">مشتری: ${esc(o.customer_name)}</span><span class="fact">تماس: ${esc(o.customer_mobile)}</span><span class="fact">${esc(o.address_snapshot)}</span></div><div class="order-facts"><span class="fact">مبلغ دریافتی: ${money(o.grand_total)}</span><span class="fact">کرایه شما: ${money(o.courier_fare)}</span><span class="fact">${payLabel(o.payment_method)}</span></div>${o.payment_method==='pos'?`<div class="notice">بانک کارت‌خوان این مأموریت: <b>${esc(o.courier_pos_bank_snapshot || 'بانک در پروفایل ثبت نشده')}</b></div>`:''}${o.payment_method==='transfer'?`<div class="notice">بانک مقصد کارت‌به‌کارت: <b>${esc(o.payment_bank_snapshot)}</b> · ${esc(o.payment_account_info?.card_masked || '')}</div>`:''}${actions?`<div class="order-actions">${actions}</div>`:''}</article>`;
  }
  async function renderCourierProfile() {
    const profile = await courierProfile(); const banks = rows(await api('banks/'));
    updateTitle('پروفایل و کارت‌خوان', 'پیک');
    $('#pageContent').innerHTML = `${heading('اطلاعات همکاری', 'پروفایل پیک', 'بانک کارت‌خوان اینجا ثبت می‌شود تا در سفارش‌های کارت‌خوان پیک برای مشتری و مدیریت مشخص باشد.')}
      <section class="panel"><div class="panel-header"><h3>وضعیت درخواست همکاری</h3>${statusPill(profile?.approval_status || 'pending', profile?.approval_status==='approved'?'تأیید شده':profile?.approval_status==='rejected'?'رد شده':'در انتظار بررسی')}</div><form id="courierProfileForm" class="form-stack"><div class="field-grid"><div class="field"><label>شهر فعالیت</label><input name="city" value="${esc(profile?.city || 'تهران')}" required></div><div class="field"><label>نوع وسیله</label><select name="vehicle_type"><option ${profile?.vehicle_type==='موتورسیکلت'?'selected':''}>موتورسیکلت</option><option ${profile?.vehicle_type==='دوچرخه'?'selected':''}>دوچرخه</option><option ${profile?.vehicle_type==='خودرو'?'selected':''}>خودرو</option></select></div><div class="field"><label>بانک کارت‌خوان</label><select name="pos_bank"><option value="">انتخاب بانک</option>${banks.map(b=>`<option value="${b.id}" ${profile?.pos_bank===b.id?'selected':''}>${esc(b.name)}</option>`).join('')}</select></div></div><div class="field"><label>توضیحات / اطلاعات تکمیلی</label><textarea name="application_note">${esc(profile?.application_note || '')}</textarea></div><button class="btn btn-primary" type="submit">ذخیره اطلاعات پروفایل</button></form></section>`;
  }
  async function renderCourierShifts() {
    const profile = await courierProfile(); const shifts = rows(await api('shifts/'));
    updateTitle('برنامه و شیفت‌ها', 'پیک');
    $('#pageContent').innerHTML = `${heading('برنامه کاری', 'انتخاب نوبت‌های سفارش', 'می‌توانی برای سفارش‌های صبح، ظهر، شام و سفارش فوری اعلام آمادگی کنی.')}
      ${profile?.approval_status!=='approved'?'<div class="notice warn">ثبت شیفت بعد از تأیید مدیریت فعال می‌شود.</div>':''}
      <section class="panel"><h3 class="section-title">ثبت برنامه جدید</h3><form id="shiftForm" class="form-stack"><div class="field"><label>روزهای فعالیت</label><div class="radio-row">${[['saturday','شنبه'],['sunday','یکشنبه'],['monday','دوشنبه'],['tuesday','سه‌شنبه'],['wednesday','چهارشنبه'],['thursday','پنجشنبه'],['friday','جمعه']].map(([v,l])=>`<label class="radio-option"><input type="checkbox" name="shiftDays" value="${v}"> ${l}</label>`).join('')}</div></div><div class="field"><label>نوبت‌ها</label><div class="radio-row">${[['morning','صبح'],['lunch','ظهر'],['dinner','شام']].map(([v,l])=>`<label class="radio-option"><input type="checkbox" name="shiftSlots" value="${v}"> ${l}</label>`).join('')}</div></div><label style="font-size:11px"><input type="checkbox" name="immediate" checked> پذیرش سفارش فوری</label><button class="btn btn-primary" type="submit" ${profile?.approval_status!=='approved'?'disabled':''}>ثبت شیفت</button></form></section>
      <section class="panel"><div class="panel-header"><h3>شیفت‌های من</h3><span class="pill">${num(shifts.length)} برنامه</span></div>${shifts.map(s=>`<article class="order-card"><div class="order-head"><b>${(s.days||[]).map(dayFa).join('، ')}</b><span class="status ${s.is_active?'approved':'neutral'}">${s.is_active?'فعال':'متوقف'}</span></div><div class="order-facts">${(s.slots||[]).map(x=>`<span class="fact">${slotNames[x]}</span>`).join('')}${s.accepts_immediate?'<span class="fact">فوری</span>':''}</div><button class="btn btn-outline btn-small" data-delete-shift="${s.id}">حذف برنامه</button></article>`).join('') || empty('برنامه‌ای ثبت نشده','فرم بالا را برای ثبت نوبت‌های کاری تکمیل کن.')}</section>`;
  }

  // -------------------- ADMIN --------------------
  async function adminData() {
    const [orders, couriers, settlements, finance] = await Promise.all([
      api('orders/'), api('couriers/'), api('settlements/'), api('finance/summary/')
    ]);
    return { orders: rows(orders), couriers: rows(couriers), settlements: rows(settlements), finance };
  }
  async function renderAdminHome() {
    const d = await adminData(); bootstrap.admin = d; const f = d.finance;
    updateTitle('نمای کلی مدیریت', 'مدیریت');
    const pendingCouriers = d.couriers.filter(c=>c.approval_status==='pending');
    const activeOrders = d.orders.filter(o=>!['delivered','cancelled'].includes(o.status));
    $('#pageContent').innerHTML = `${heading('کنترل مرکزی نان‌راه', 'داشبورد مدیریت', 'عملیات شهر، شبکه پیک، تسویه فروشنده و سود مشارکت در یک نمای واحد.')}
      <div class="metric-grid">${metric('فروش ناخالص نان', money(f.gmv), '▤', `${num(f.orders_count)} سفارش تحویل‌شده`)}${metric('درآمد پلتفرم', money(f.platform_revenue), '↗', 'فروش اختصاصی + کمیسیون + خدمات + ارسال')}${metric('هزینه‌های مستقیم', money(f.platform_costs), '↘', 'بهای نان اختصاصی + کرایه پیک + هزینه متغیر')}${metric('سود مشارکت', money(f.contribution_profit), '◈', 'پیش از هزینه‌های ثابت و مالیات')}</div>
      <div class="grid-2"><section class="panel"><div class="panel-header"><h3>سفارش‌های در جریان</h3><a class="btn btn-outline btn-small" href="#orders">مدیریت سفارش‌ها</a></div><div class="order-list">${activeOrders.slice(0,4).map(o=>orderCard(o,true)).join('') || empty('سفارش فعالی وجود ندارد','')}</div></section><section class="panel"><div class="panel-header"><h3>درخواست پیک</h3><a class="btn btn-outline btn-small" href="#couriers">مشاهده همه</a></div>${pendingCouriers.slice(0,4).map(c=>`<article class="order-card"><div class="order-head"><b>${esc(c.full_name)}</b>${statusPill(c.approval_status,'در انتظار بررسی')}</div><div class="order-facts"><span class="fact">${esc(c.mobile)}</span><span class="fact">${esc(c.city)}</span><span class="fact">بانک کارت‌خوان: ${esc(c.pos_bank_name||'ثبت نشده')}</span></div></article>`).join('') || empty('درخواست جدیدی وجود ندارد','')}</section></div>`;
  }
  async function renderAdminOrders() {
    const d = await adminData(); bootstrap.admin = d;
    const approved = d.couriers.filter(c=>c.approval_status==='approved');
    updateTitle('مدیریت سفارش‌ها', 'مدیریت');
    $('#pageContent').innerHTML = `${heading('کنترل عملیات', 'تخصیص سفارش به پیک', 'فقط پیک تأییدشده قابل تخصیص است. بانک کارت‌خوان پیک در سفارش ثبت می‌شود.')}
      <div class="order-list">${d.orders.map(o=>`<article class="order-card"><div class="order-head"><div><b>${esc(o.code)} · ${esc(o.customer_name)}</b><small>${esc(o.merchant_name)} · ${dateLabel(o.created_at)}</small></div>${statusPill(o.status,o.status_label)}</div><div class="order-facts"><span class="fact">${esc(o.delivery_label)}</span><span class="fact">${payLabel(o.payment_method)}</span><span class="fact">${money(o.grand_total)}</span><span class="fact">${esc(o.address_snapshot)}</span></div><div class="order-facts"><span class="fact">پیک: ${esc(o.courier_name||'تخصیص‌نیافته')}</span>${o.courier_pos_bank_snapshot?`<span class="fact">کارت‌خوان: ${esc(o.courier_pos_bank_snapshot)}</span>`:''}</div>
      ${o.status==='ready'?`<div class="order-actions"><select class="text-input" style="max-width:240px" id="assign-${o.id}"><option value="">انتخاب پیک تأییدشده</option>${approved.map(c=>`<option value="${c.id}">${esc(c.full_name)} · ${esc(c.pos_bank_name||'بدون کارت‌خوان')}</option>`).join('')}</select><button class="btn btn-primary btn-small" data-assign-order="${o.id}">تخصیص پیک</button></div>`:''}
      ${['transfer','pos'].includes(o.payment_method) && o.payment_status!=='paid' && o.status==='delivered'?`<div class="order-actions"><button class="btn btn-amber btn-small" data-order-action="confirm-payment" data-id="${o.id}">تأیید پرداخت ${o.payment_method==='pos'?'کارت‌خوان':'کارت‌به‌کارت'}</button></div>`:''}
      </article>`).join('') || empty('سفارشی ثبت نشده','پس از ثبت مشتری در این فهرست ظاهر می‌شود.')}</div>`;
  }
  async function renderAdminCouriers() {
    const couriers = rows(await api('couriers/')); updateTitle('تأیید و مدیریت پیک‌ها', 'مدیریت');
    const pending = couriers.filter(c=>c.approval_status==='pending'); const approved = couriers.filter(c=>c.approval_status==='approved'); const rejected = couriers.filter(c=>c.approval_status==='rejected');
    $('#pageContent').innerHTML = `${heading('مدیریت شبکه توزیع', 'درخواست همکاری پیک‌ها', 'پیک تا پیش از تأیید مدیریت به سفارش‌ها دسترسی ندارد.')}
      <section class="panel"><div class="panel-header"><h3>در انتظار بررسی (${num(pending.length)})</h3></div>${pending.map(c=>`<article class="order-card"><div class="order-head"><div><b>${esc(c.full_name)}</b><small>${esc(c.mobile)} · ${esc(c.city)} · ${esc(c.vehicle_type)}</small></div>${statusPill(c.approval_status)}</div><div class="order-facts"><span class="fact">بانک کارت‌خوان: ${esc(c.pos_bank_name||'ثبت نشده')}</span><span class="fact">${esc(c.application_note||'توضیحی ثبت نشده')}</span></div><div class="order-actions"><button class="btn btn-primary btn-small" data-courier-decision="approve" data-id="${c.id}">تأیید همکاری</button><button class="btn btn-danger btn-small" data-courier-decision="reject" data-id="${c.id}">رد درخواست</button></div></article>`).join('') || empty('درخواست معوقی وجود ندارد','')}</section>
      <section class="panel"><div class="panel-header"><h3>پیک‌های تأییدشده (${num(approved.length)})</h3></div><div class="table-wrap"><table><thead><tr><th>نام</th><th>موبایل</th><th>شهر</th><th>بانک کارت‌خوان</th><th>وضعیت</th></tr></thead><tbody>${approved.map(c=>`<tr><td>${esc(c.full_name)}</td><td>${esc(c.mobile)}</td><td>${esc(c.city)}</td><td>${esc(c.pos_bank_name||'—')}</td><td>${statusPill(c.approval_status)}</td></tr>`).join('')}</tbody></table></div></section>
      ${rejected.length?`<section class="panel"><h3 class="section-title">درخواست‌های ردشده</h3>${rejected.map(c=>`<span class="pill red">${esc(c.full_name)}</span>`).join(' ')}</section>`:''}`;
  }
  async function renderAdminFinance() {
    const [f, ledger] = await Promise.all([api('finance/summary/'), api('ledger/')]); updateTitle('حسابداری و سود', 'مدیریت');
    $('#pageContent').innerHTML = `${heading('گزارش مالی', 'سود واقعی‌تر، نه جمع سفارش‌ها', 'ارقام بر اساس سفارش‌های تحویل‌شده و سندهای مالی ثبت‌شده در سرور محاسبه می‌شوند.')}
      <div class="metric-grid">${metric('GMV / فروش ناخالص نان', money(f.gmv), '▤', 'جمع ارزش اقلام سفارش')}${metric('فروش اختصاصی', money(f.owned_total), '◈', `بهای تمام‌شده: ${money(f.owned_cogs)}`)}${metric('کمیسیون بازارگاه', money(f.commission_amount), '٪', `فروش بازارگاه: ${money(f.marketplace_total)}`)}${metric('سود مشارکت', money(f.contribution_profit), '↗', 'درآمد پلتفرم منهای هزینه‌های مستقیم')}</div>
      <div class="grid-2"><section class="panel"><h3 class="section-title">درآمدهای پلتفرم</h3><div class="summary-list">${financeRow('فروش اختصاصی نان‌راه',f.owned_total)}${financeRow('کمیسیون فروشندگان',f.commission_amount)}${financeRow('هزینه خدمات سفارش',f.service_fee)}${financeRow('کرایه دریافتی از مشتری',f.delivery_fee)}<div class="summary-row total"><span>جمع درآمد</span><b>${money(f.platform_revenue)}</b></div></div></section><section class="panel"><h3 class="section-title">هزینه‌های مستقیم</h3><div class="summary-list">${financeRow('بهای تمام‌شده نان اختصاصی',f.owned_cogs)}${financeRow('کرایه پرداختنی پیک',f.courier_fare)}${financeRow('هزینه متغیر سفارش',f.variable_cost)}<div class="summary-row total"><span>جمع هزینه</span><b>${money(f.platform_costs)}</b></div></div></section></div>
      <div class="grid-2"><section class="panel"><h3 class="section-title">تعهدات و وجوه در گردش</h3><div class="summary-list">${financeRow('بدهی تسویه فروشندگان',f.pending_merchant_settlements)}${financeRow('بدهی کرایه پیک‌ها',f.pending_courier_settlements)}${financeRow('وجه نقد نزد پیک‌ها',f.cash_held_by_couriers)}${financeRow('مطالبات پرداخت‌نشده مشتری',f.pending_customer_receivables)}${financeRow('حاشیه لجستیک',f.logistics_margin)}<div class="notice">بهای تأمین فروشنده بازارگاه (${money(f.marketplace_vendor_cost_info)}) فقط اطلاعاتی است و هزینه نان‌راه محسوب نمی‌شود.</div></div></section><section class="panel"><h3 class="section-title">توضیح سود مشارکت</h3><div class="notice">سود مشارکت = فروش اختصاصی − بهای تمام‌شده نان اختصاصی + کمیسیون + خدمات + کرایه مشتری − کرایه پیک − هزینه متغیر.</div><div class="summary-row total"><span>سود مشارکت ثبت‌شده</span><b>${money(f.contribution_profit)}</b></div><p class="muted" style="font-size:10px;line-height:1.9">این عدد سود خالص نیست؛ هزینه حقوق، بازاریابی، اجاره، مالیات، استهلاک و هزینه‌های مرکزی در آن لحاظ نشده‌اند.</p></section></div>
      <section class="panel"><div class="panel-header"><h3>دفتر روزنامه سفارش‌ها</h3><span class="pill">${num(rows(ledger).length)} ردیف آخر</span></div><div class="table-wrap"><table><thead><tr><th>سفارش</th><th>دفتر</th><th>حساب</th><th>سمت</th><th>مبلغ</th><th>شرح</th></tr></thead><tbody>${rows(ledger).map(e=>`<tr><td>${esc(e.order_code)}</td><td>${e.journal==='sale'?'فروش':e.journal==='cost'?'هزینه':e.journal==='collection'?'دریافت وجه':'واریز وجه نقد'}</td><td>${esc(e.account)}</td><td>${e.direction==='debit'?'بدهکار':'بستانکار'}</td><td>${money(e.amount)}</td><td>${esc(e.description)}</td></tr>`).join('') || '<tr><td colspan="6">هنوز سند مالی ثبت نشده است.</td></tr>'}</tbody></table></div></section>`;
  }
  function financeRow(label, value) { return `<div class="summary-row"><span>${label}</span><b>${money(value)}</b></div>`; }
  async function renderAdminSettlements() {
    const settlements = rows(await api('settlements/')); updateTitle('تسویه‌ها', 'مدیریت');
    $('#pageContent').innerHTML = `${heading('پرداخت‌های داخلی', 'تسویه فروشندگان و پیک‌ها', 'ثبت تسویه فقط پس از بررسی وجه و خارج از این نمونه انجام می‌شود. هر تسویه شناسه و وضعیت مستقل دارد.')}
      <div class="order-list">${settlements.map(s=>`<article class="order-card"><div class="order-head"><div><b>${s.kind==='merchant'?'تسویه فروشنده':'پرداخت کرایه پیک'} · ${esc(s.order_code)}</b><small>${esc(s.recipient_name)} · ${dateLabel(s.created_at)}</small></div>${statusPill(s.status,s.status==='paid'?'پرداخت‌شده':'در انتظار پرداخت')}</div><div class="order-facts"><span class="fact">مبلغ: ${money(s.amount)}</span><span class="fact">شماره پیگیری: ${esc(s.reference||'ثبت نشده')}</span></div>${s.status==='pending'?`<div class="order-actions"><button class="btn btn-primary btn-small" data-mark-settlement="${s.id}">ثبت پرداخت انجام‌شده</button></div>`:''}</article>`).join('') || empty('هنوز تسویه‌ای ثبت نشده','پس از تحویل سفارش و ثبت سند مالی، تعهدات فروشنده و پیک در اینجا ساخته می‌شوند.')}</div>`;
  }
  async function renderAdminSettings() {
    const config = await api('pricing/'); updateTitle('تنظیمات مالی', 'مدیریت');
    const fees = config.delivery_fees || {}; const fares = config.courier_fares || {};
    $('#pageContent').innerHTML = `${heading('پارامترهای عملیاتی', 'تنظیم نرخ‌ها', 'مقادیر این صفحه فقط روی سفارش‌های جدید اعمال می‌شوند؛ مبالغ سفارش قبلی تغییر نمی‌کند.')}
      <form id="pricingForm" class="panel form-stack"><div class="field-grid"><div class="field"><label>کمیسیون پیش‌فرض بازارگاه (%)</label><input name="commission_default" type="number" step="0.1" min="0" max="50" value="${config.commission_default}"></div><div class="field"><label>هزینه خدمات هر سفارش (تومان)</label><input name="service_fee" type="number" min="0" value="${config.service_fee}"></div><div class="field"><label>هزینه متغیر هر سفارش (تومان)</label><input name="variable_cost" type="number" min="0" value="${config.variable_cost}"></div></div><h3 class="section-title">کرایه دریافتی مشتری و پرداختی پیک</h3><div class="table-wrap"><table><thead><tr><th>نوع سفارش</th><th>کرایه مشتری</th><th>کرایه پیک</th><th>حاشیه خام</th></tr></thead><tbody>${[['immediate','فوری'],['morning','صبح'],['lunch','ظهر'],['dinner','شام']].map(([k,l])=>`<tr><td>${l}</td><td><input class="text-input" style="width:130px" type="number" min="0" name="delivery_${k}" value="${fees[k]||0}"></td><td><input class="text-input" style="width:130px" type="number" min="0" name="courier_${k}" value="${fares[k]||0}"></td><td>${money((fees[k]||0)-(fares[k]||0))}</td></tr>`).join('')}</tbody></table></div><button class="btn btn-primary" type="submit">ذخیره تنظیمات</button></form>`;
  }

  // -------------------- EVENTS --------------------
  function modal(content) { $('#modalHost').innerHTML = `<div class="modal-backdrop" id="modalBackdrop"><div class="modal"><div class="modal-head"><h3>افزودن نشانی</h3><button class="close-button" data-close-modal>×</button></div>${content}</div></div>`; }
  function closeModal() { $('#modalHost').innerHTML = ''; }
  function refresh() { render().catch(err => toast(err.message, true)); }

  document.addEventListener('submit', async e => {
    if (e.target.id === 'loginForm') {
      e.preventDefault(); await doLogin($('#mobileInput').value.trim(), $('#roleInput').value, $('#otpInput').value.trim());
    }
    if (e.target.id === 'subscriptionForm') {
      e.preventDefault(); const fd = new FormData(e.target);
      const payload = { product: Number(fd.get('product')), address: Number(fd.get('address')), quantity: Number(fd.get('quantity')), slot: fd.get('slot'), days: fd.getAll('days') };
      try { await api('subscriptions/', { method: 'POST', body: JSON.stringify(payload) }); toast('اشتراک با موفقیت ثبت شد.'); await render(); } catch (err) { toast(err.message, true); }
    }
    if (e.target.id === 'courierProfileForm') {
      e.preventDefault(); const fd = new FormData(e.target); const payload = Object.fromEntries(fd.entries());
      if (payload.pos_bank) payload.pos_bank = Number(payload.pos_bank); else delete payload.pos_bank;
      try { await api('courier-profile/', { method: 'POST', body: JSON.stringify(payload) }); toast('اطلاعات پروفایل ذخیره شد.'); await render(); } catch (err) { toast(err.message, true); }
    }
    if (e.target.id === 'shiftForm') {
      e.preventDefault(); const fd = new FormData(e.target); const payload = { days: fd.getAll('shiftDays'), slots: fd.getAll('shiftSlots'), accepts_immediate: fd.get('immediate') === 'on', is_active: true };
      if (!payload.days.length || (!payload.slots.length && !payload.accepts_immediate)) { toast('روز و حداقل یک نوبت را انتخاب کن.', true); return; }
      try { await api('shifts/', { method: 'POST', body: JSON.stringify(payload) }); toast('شیفت ثبت شد.'); await render(); } catch (err) { toast(err.message, true); }
    }
    if (e.target.id === 'pricingForm') {
      e.preventDefault(); const fd = new FormData(e.target); const payload = { commission_default: Number(fd.get('commission_default')), service_fee: Number(fd.get('service_fee')), variable_cost: Number(fd.get('variable_cost')), delivery_fees: {}, courier_fares: {} };
      ['immediate','morning','lunch','dinner'].forEach(k=>{payload.delivery_fees[k]=Number(fd.get(`delivery_${k}`));payload.courier_fares[k]=Number(fd.get(`courier_${k}`));});
      try { await api('pricing/', { method: 'PATCH', body: JSON.stringify(payload) }); toast('تنظیمات مالی ذخیره شد.'); await render(); } catch (err) { toast(err.message, true); }
    }
    if (e.target.id === 'addressForm') {
      e.preventDefault(); const fd = new FormData(e.target); const payload = Object.fromEntries(fd.entries()); payload.is_default = fd.get('is_default') === 'on';
      try { await api('addresses/', { method: 'POST', body: JSON.stringify(payload) }); closeModal(); toast('نشانی ذخیره شد.'); await render(); } catch (err) { toast(err.message, true); }
    }
  });

  document.addEventListener('click', async e => {
    const target = e.target.closest('button,a'); if (!target) return;
    if (target.dataset.demoRole) {
      $('#roleInput').value = target.dataset.demoRole; $('#mobileInput').value = target.dataset.demoMobile; $('#otpInput').value = '1234'; return;
    }
    if (target.id === 'logoutButton') { e.preventDefault(); logout(); return; }
    if (target.id === 'menuToggle') { $('#sidebar').classList.toggle('open'); return; }
    if (target.hasAttribute('data-add-product')) { addProduct(target.dataset.addProduct); return; }
    if (target.id === 'addAddress') {
      modal(`<form id="addressForm" class="form-stack"><div class="field"><label>عنوان نشانی</label><input name="title" required placeholder="خانه، محل کار…"></div><div class="field"><label>شهر</label><input name="city" value="تهران" required></div><div class="field"><label>نشانی کامل</label><textarea name="address_line" required placeholder="خیابان، کوچه، پلاک"></textarea></div><div class="field"><label>جزئیات تحویل</label><input name="details" placeholder="طبقه، واحد، توضیح"></div><label style="font-size:11px"><input type="checkbox" name="is_default"> نشانی پیش‌فرض باشد</label><button class="btn btn-primary" type="submit">ذخیره نشانی</button></form>`); return;
    }
    if (target.hasAttribute('data-delete-address')) {
      if (!confirm('این نشانی حذف شود؟')) return;
      try { await api(`addresses/${target.dataset.deleteAddress}/`, { method: 'DELETE' }); toast('نشانی حذف شد.'); await render(); } catch (err) { toast(err.message, true); } return;
    }
    if (target.hasAttribute('data-default-address')) {
      try { const list = rows(await api('addresses/')); const a = list.find(x=>x.id===Number(target.dataset.defaultAddress)); if (a) await api(`addresses/${a.id}/`, { method:'PATCH', body:JSON.stringify({is_default:true}) }); toast('نشانی پیش‌فرض تغییر کرد.'); await render(); } catch(err){toast(err.message,true);} return;
    }
    if (target.hasAttribute('data-cart-minus') || target.hasAttribute('data-cart-plus') || target.hasAttribute('data-cart-remove')) {
      const id = Number(target.dataset.cartMinus || target.dataset.cartPlus || target.dataset.cartRemove); const item = cart.find(x=>x.product_id===id);
      if (item) { if (target.hasAttribute('data-cart-minus')) item.quantity--; else if (target.hasAttribute('data-cart-plus')) item.quantity++; else item.quantity=0; }
      cart = cart.filter(x=>x.quantity>0); saveCart(); await render(); return;
    }
    if (target.id === 'clearCart') { cart=[]; saveCart(); await render(); return; }
    if (target.id === 'placeOrder') {
      if (!$('#confirmOrder')?.checked) { toast('ابتدا مبلغ و نشانی را تأیید کن.', true); return; }
      if (!cart.length) { toast('سبد خرید خالی است.', true); return; }
      const slot = $('#deliveryType').value;
      const timeMap = { immediate: ['در اولین فرصت', null], morning: ['۷ تا ۹', '07:00:00'], lunch: ['۱۲ تا ۱۴', '12:00:00'], dinner: ['۱۸ تا ۲۰', '18:00:00'] };
      const date = $('#deliveryDate')?.value;
      if (slot !== 'immediate' && !date) { toast('تاریخ تحویل را انتخاب کن.', true); return; }
      const payload = { items: cart.map(x=>({product_id:x.product_id,quantity:x.quantity})), address_id:Number($('#checkoutAddress').value), delivery_type:slot, delivery_window: slot === 'immediate' ? timeMap[slot][0] : `${date} · ${timeMap[slot][0]}`, payment_method:$('#paymentMethod').value, customer_note:$('#customerNote').value };
      if (slot !== 'immediate') payload.scheduled_for = new Date(`${date}T${timeMap[slot][1]}+03:30`).toISOString();
      if (payload.payment_method === 'transfer') payload.payment_account_id = Number($('#paymentAccount').value);
      target.disabled = true; target.textContent = 'در حال ثبت…';
      try { const order = await api('orders/', { method:'POST', body:JSON.stringify(payload) }); cart=[]; saveCart(); toast(`سفارش ${order.code} ثبت شد.`); location.hash='#orders'; } catch(err) { toast(err.message,true); target.disabled=false; target.textContent='ثبت سفارش'; } return;
    }
    if (target.hasAttribute('data-save-product')) {
      const id = target.dataset.saveProduct; const price = Number($(`#price-${id}`).value); const costField = $(`#cost-${id}`);
      const payload = { price };
      if (costField && !costField.disabled) payload.cost = Number(costField.value);
      if (!Number.isFinite(price) || price < 0 || (payload.cost !== undefined && (!Number.isFinite(payload.cost) || payload.cost < 0))) { toast('قیمت و بهای تأمین باید عدد معتبر و غیرمنفی باشند.', true); return; }
      try { await api(`products/${id}/`, { method:'PATCH', body:JSON.stringify(payload) }); toast('اطلاعات محصول ذخیره شد.'); await render(); } catch(err) { toast(err.message,true); } return;
    }
    if (target.hasAttribute('data-admin-save-product')) {
      const id = target.dataset.adminSaveProduct;
      const payload = { price: Number($(`#admin-price-${id}`).value), cost: Number($(`#admin-cost-${id}`).value), sales_mode: $(`#admin-mode-${id}`).value, commission_rate: Number($(`#admin-commission-${id}`).value), is_available: $(`#admin-active-${id}`).checked };
      if (Object.values(payload).some(v=>typeof v==='number' && (!Number.isFinite(v) || v < 0)) || payload.commission_rate > 50) { toast('مقادیر مالی محصول معتبر نیست.', true); return; }
      try { await api(`products/${id}/`, { method:'PATCH', body:JSON.stringify(payload) }); toast('قیمت، بهای تمام‌شده و مدل فروش ذخیره شد.'); await render(); } catch(err) { toast(err.message,true); } return;
    }
    if (target.hasAttribute('data-order-action')) {
      const id = target.dataset.id, action = target.dataset.orderAction;
      const payload = {};
      if (action === 'deliver' && target.dataset.paymentMethod === 'pos') {
        const reference = prompt('کد پیگیری رسید کارت‌خوان را وارد کنید:') || '';
        if (!reference.trim()) { toast('ثبت کد پیگیری کارت‌خوان الزامی است.', true); return; }
        payload.payment_reference = reference.trim();
      }
      try { await api(`orders/${id}/${action}/`, { method:'POST', body:JSON.stringify(payload) }); toast('وضعیت سفارش به‌روزرسانی شد.'); await render(); } catch(err) { toast(err.message,true); } return;
    }
    if (target.hasAttribute('data-assign-order')) {
      const id = target.dataset.assignOrder; const courierId = $(`#assign-${id}`).value;
      if (!courierId) { toast('ابتدا پیک را انتخاب کن.',true); return; }
      try { await api(`orders/${id}/assign-courier/`,{method:'POST',body:JSON.stringify({courier_id:Number(courierId)})}); toast('پیک به سفارش تخصیص داده شد.'); await render(); } catch(err){toast(err.message,true);} return;
    }
    if (target.hasAttribute('data-courier-decision')) {
      const id = target.dataset.id, action = target.dataset.courierDecision;
      try { await api(`couriers/${id}/${action}/`,{method:'POST',body:JSON.stringify({})}); toast(action==='approve'?'پیک تأیید شد.':'درخواست پیک رد شد.'); await render(); } catch(err){toast(err.message,true);} return;
    }
    if (target.hasAttribute('data-mark-settlement')) {
      const id=target.dataset.markSettlement; const reference=prompt('شماره پیگیری پرداخت را وارد کنید (اختیاری):')||'';
      try { await api(`settlements/${id}/mark-paid/`,{method:'POST',body:JSON.stringify({reference})}); toast('تسویه به‌عنوان پرداخت‌شده ثبت شد.'); await render(); } catch(err){toast(err.message,true);} return;
    }
    if (target.hasAttribute('data-delete-shift')) {
      if(!confirm('این شیفت حذف شود؟'))return;
      try{await api(`shifts/${target.dataset.deleteShift}/`,{method:'DELETE'});toast('شیفت حذف شد.');await render();}catch(err){toast(err.message,true);}return;
    }
    if (target.hasAttribute('data-toggle-subscription')) {
      const id=target.dataset.toggleSubscription, status=target.dataset.nextStatus;
      try{await api(`subscriptions/${id}/`,{method:'PATCH',body:JSON.stringify({status})});toast('وضعیت اشتراک تغییر کرد.');await render();}catch(err){toast(err.message,true);}return;
    }
    if (target.hasAttribute('data-close-modal') || target.id === 'modalBackdrop') { closeModal(); return; }
  });

  document.addEventListener('input', e => {
    if (e.target.id === 'productSearch') {
      pageSearch = e.target.value;
      const list = (bootstrap.products || []).filter(p => !pageSearch || `${p.name} ${p.category} ${p.merchant_name}`.toLowerCase().includes(pageSearch.toLowerCase()));
      const grid = $('#productGrid'); if (grid) grid.innerHTML = list.map(productCard).join('') || empty('محصولی پیدا نشد','عبارت جست‌وجو را تغییر بده.');
    }
  });
  document.addEventListener('change', e => {
    if (e.target.id === 'categoryFilter') {
      const category = e.target.value; const list = (bootstrap.products || []).filter(p => (!pageSearch || `${p.name} ${p.category} ${p.merchant_name}`.toLowerCase().includes(pageSearch.toLowerCase())) && (!category || p.category===category));
      const grid = $('#productGrid'); if (grid) grid.innerHTML = list.map(productCard).join('') || empty('محصولی پیدا نشد','فیلتر را تغییر بده.');
    }
  });
  function logout(callServer = true) {
    const oldToken = token; token=''; currentUser=null; bootstrap={}; localStorage.removeItem(TOKEN_KEY);
    if (callServer && oldToken) fetch(API+'auth/logout/', {method:'POST',headers:{Authorization:`Token ${oldToken}`,'Content-Type':'application/json'},body:'{}'}).catch(()=>{});
    showLogin(); location.hash='';
  }
  window.addEventListener('hashchange', () => { $('#sidebar').classList.remove('open'); refresh(); });

  async function boot() {
    if (!token) { showLogin(); return; }
    try { currentUser = await api('auth/me/'); await loadBootstrap(); showApp(); updateHeader(); await render(); }
    catch { logout(false); }
  }
  boot();
})();
