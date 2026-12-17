/* Same-origin music embed helper. It keeps the iframe alive across collapse. */
(function () {
  'use strict';
  function mountMusicEmbed(host, options) {
    if (!host || host.dataset.musicEmbedMounted) return host?.querySelector('details');
    options = options || {};
    host.dataset.musicEmbedMounted = 'true';
    var details = document.createElement('details');
    details.className = 'music-embed-host';
    var summary = document.createElement('summary');
    summary.innerHTML = '<span class="music-embed-arrow" aria-hidden="true">›</span><strong>音乐</strong><span class="music-embed-current">展开听歌</span>';
    var frame = document.createElement('iframe');
    frame.title = '音乐播放器';
    frame.loading = 'lazy';
    frame.allow = 'autoplay';
    frame.src = options.src || '/weiqi/music/?embed';
    frame.className = 'music-embed-frame';
    details.append(summary, frame);
    host.append(details);
    window.addEventListener('message', function (event) {
      if (event.origin !== location.origin || event.source !== frame.contentWindow) return;
      if (event.data && event.data.type === 'music-current-title') {
        summary.querySelector('.music-embed-current').textContent = event.data.title || '展开听歌';
      }
    });
    return details;
  }
  window.mountMusicEmbed = mountMusicEmbed;
  document.querySelectorAll('[data-music-embed]').forEach(function (host) { mountMusicEmbed(host); });
}());
