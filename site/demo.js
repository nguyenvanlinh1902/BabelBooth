// Nghe thử: hai bản thu chạy cùng lúc, công tắc chỉ chọn bản nào được nghe.
const stage = document.querySelector('.stage'), data = JSON.parse(document.querySelector('#demo').textContent);
const [original, booth] = stage.querySelectorAll('audio'), play = stage.querySelector('.play'), toggle = stage.querySelector('.switch');
const big = stage.querySelector('.big'), small = stage.querySelector('.small'), head = stage.querySelector('.head');
const bars = [...stage.querySelectorAll('.track')].map(track => [...track.children]);
let on = true;

// Nạp trọn hai bản thu để tua được cả khi máy chủ không hỗ trợ.
const ready = Promise.all([original, booth].map(async audio => { audio.src = URL.createObjectURL(await (await fetch(audio.src)).blob()); })).catch(() => {});

const draw = () => {
  const now = booth.currentTime;
  const said = data.lines.findLast(line => now >= line.a) ?? data.lines[0], read = data.lines.findLast(line => now >= line.c);
  big.textContent = on ? (read ?? data.lines[0]).vi : '';
  small.textContent = on ? (read ?? data.lines[0]).en : '';
  stage.dataset.scene = data.lines.indexOf(said);
  const done = now / data.length;
  head.style.left = done * 100 + '%';
  bars.forEach(track => track.forEach((bar, i) => bar.classList.toggle('past', i / track.length < done)));
  if (!booth.paused) requestAnimationFrame(draw);
};
const listen = () => { original.muted = on; booth.muted = !on; };
const flip = () => {
  on = !on;
  toggle.setAttribute('aria-checked', on);
  stage.classList.toggle('off', !on);
  original.currentTime = booth.currentTime;
  listen(); draw();
};
const start = async () => {
  if (!booth.paused) { booth.pause(); original.pause(); return; }
  await ready;
  original.currentTime = booth.currentTime;
  listen();
  await Promise.all([booth.play(), original.play()]);
};
play.addEventListener('click', start);
document.querySelector('.try').addEventListener('click', () => { stage.scrollIntoView({ block: 'center', behavior: 'smooth' }); if (booth.paused) start(); });
toggle.addEventListener('click', flip);
stage.querySelector('.tracks').addEventListener('click', event => {
  const box = event.currentTarget.getBoundingClientRect();
  booth.currentTime = original.currentTime = (event.clientX - box.left) / box.width * data.length;
  draw();
});
booth.addEventListener('play', () => { stage.classList.add('playing'); play.setAttribute('aria-label', play.dataset.pause); draw(); });
booth.addEventListener('pause', () => { stage.classList.remove('playing'); play.setAttribute('aria-label', play.dataset.play); });
booth.addEventListener('ended', () => { booth.currentTime = original.currentTime = 0; original.pause(); draw(); });
