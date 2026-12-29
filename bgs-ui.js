/* সেটিংস → API চাবি তৈরি */
(function () {
  var MINE = 'bgs_device';
  function device() {
    var d = localStorage.getItem(MINE);
    if (!d) {
      d = Array.from(crypto.getRandomValues(new Uint8Array(16)), function (x) { return x.toString(16).padStart(2, '0'); }).join('');
      localStorage.setItem(MINE, d);
    }
    return d;
  }
  function el(tag, text, css) {
    var e = document.createElement(tag);
    if (text) e.textContent = text;
    if (css) e.style.cssText = css;
    return e;
  }
  var field = 'display:block;width:100%;box-sizing:border-box;margin:6px 0;padding:11px;border-radius:12px;border:1px solid #2e7d4f;background:transparent;color:inherit;font:inherit';

  function form() {
    var box = el('div', '', 'padding:8px 0 14px');
    box.hidden = true;
    var name = el('input', '', field), link = el('input', '', field);
    name.placeholder = 'প্রজেক্টের নাম';
    name.maxLength = 80;
    link.placeholder = 'সাইট বা অ্যাপের link (https://...)';
    link.type = 'url';
    link.maxLength = 300;
    var make = el('button', 'চাবি তৈরি করুন'), msg = el('p', '', 'margin:8px 0;word-break:break-all');
    make.type = 'button';
    msg.setAttribute('aria-live', 'polite');
    var out = el('input', '', field), copy = el('button', 'কপি করুন');
    out.readOnly = true;
    out.hidden = copy.hidden = true;
    copy.type = 'button';
    make.style.cssText = copy.style.cssText = 'padding:10px 18px;border-radius:999px;border:1px solid #2e7d4f;background:transparent;color:inherit;font:inherit';
    copy.onclick = function () {
      out.select();
      Promise.resolve().then(function () { return navigator.clipboard.writeText(out.value); })
        .then(function () { copy.textContent = 'কপি হয়েছে'; })
        .catch(function () { copy.textContent = 'চেপে ধরে কপি করুন'; });
    };
    make.onclick = function () {
      make.disabled = true;
      msg.textContent = 'অপেক্ষা করুন...';
      Promise.resolve().then(function () {
        return fetch('/api/bgs', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ name: name.value.trim(), link: link.value.trim(), device: device() })
        });
      }).then(function (r) { return r.json(); }).then(function (j) {
        if (!j.ok) { msg.textContent = j.message || 'চাবি তৈরি হয়নি'; make.disabled = false; return; }
        out.value = j.key;
        out.hidden = copy.hidden = false;
        name.hidden = link.hidden = make.hidden = true;
        msg.textContent = 'চাবিটি এখনই সেভ করুন, পরে আর দেখানো হবে না। কাউকে দেখাবেন না, স্ক্রিনশটও দেবেন না।';
      }).catch(function () {
        msg.textContent = 'সংযোগে সমস্যা হয়েছে, আবার চেষ্টা করুন';
        make.disabled = false;
      });
    };
    box.append(name, link, make, msg, out, copy);
    return box;
  }

  function add() {
    var del = document.querySelector('#pane .row button[onclick="clearAll()"]');
    if (!del || del.closest('#pane').querySelector('#bgsRow')) return;
    var row = el('div'), btn = el('button', 'জেনারেট'), box = form();
    row.className = 'row';
    row.id = 'bgsRow';
    btn.type = 'button';
    btn.onclick = function () { box.hidden = !box.hidden; };
    row.append(el('b', 'API চাবি'), btn);
    del.closest('.row').before(row, box);
  }
  new MutationObserver(add).observe(document.documentElement, { childList: true, subtree: true });
  add();
})();
