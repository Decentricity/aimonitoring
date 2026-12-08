(function () {
  document.querySelectorAll('.code').forEach(function (block) {
    var code = block.querySelector('code');
    if (!code) return;
    var bar = block.querySelector('.bar');
    if (!bar) {
      bar = document.createElement('div');
      bar.className = 'bar';
      block.insertBefore(bar, block.firstChild);
    }
    var label = document.createElement('span');
    label.textContent = block.dataset.lang || 'text';
    bar.appendChild(label);
    var btn = document.createElement('button');
    btn.type = 'button';
    btn.textContent = 'Copy';
    bar.appendChild(btn);
    btn.addEventListener('click', function () {
      var ta = document.createElement('textarea');
      ta.value = code.innerText;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      var ok = false;
      try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
      document.body.removeChild(ta);
      btn.textContent = ok ? 'Copied!' : 'Select & copy';
      setTimeout(function () { btn.textContent = 'Copy'; }, 1500);
    });
  });
})();
