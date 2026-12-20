// A solid blue 3D ribbon behind the page: it drifts, twists as you scroll and sweeps left to right.
(function () {
  const cv = document.getElementById('ribbon');
  if (!cv || !window.THREE) { if (cv) cv.hidden = true; return; }
  const T = window.THREE;
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  let renderer;
  try { renderer = new T.WebGLRenderer({ canvas: cv, alpha: true, antialias: true }); }
  catch (e) { cv.hidden = true; return; }
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));

  const scene = new T.Scene();
  const camera = new T.PerspectiveCamera(35, 1, 0.1, 50);
  camera.position.set(0, 0, 6.5);
  scene.add(new T.HemisphereLight(0xffffff, 0x7f8dff, 0.95));
  const sun = new T.DirectionalLight(0xffffff, 1.2); sun.position.set(2, 3, 4); scene.add(sun);

  const N = 240, HALF = 0.55;
  const geo = new T.BufferGeometry();
  const pos = new Float32Array(N * 2 * 3);
  const idx = [];
  for (let i = 0; i < N - 1; i++) { const a = i * 2; idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); }
  geo.setIndex(idx);
  geo.setAttribute('position', new T.BufferAttribute(pos, 3));
  const mesh = new T.Mesh(geo, new T.MeshStandardMaterial({ color: 0x2f5bff, roughness: 0.38, side: T.DoubleSide }));
  scene.add(mesh);

  const P = (u, t) => new T.Vector3((u - 0.5) * 7.6,
    Math.sin(u * 6.283 + t * 0.6) * 0.9 + Math.sin(u * 12.5 + t * 0.4) * 0.18,
    Math.cos(u * 5.0 + t * 0.5) * 0.9);
  const up = new T.Vector3(0, 1, 0), tan = new T.Vector3(), side = new T.Vector3(), nor = new T.Vector3(), w = new T.Vector3();

  function build(t, twist) {
    for (let i = 0; i < N; i++) {
      const u = i / (N - 1), p = P(u, t);
      tan.copy(P(Math.min(1, u + 0.004), t)).sub(P(Math.max(0, u - 0.004), t)).normalize();
      side.crossVectors(tan, up).normalize(); nor.crossVectors(side, tan);
      const a = u * Math.PI * 2.4 + t * 0.35 + twist;
      w.copy(side).multiplyScalar(Math.cos(a)).addScaledVector(nor, Math.sin(a)).multiplyScalar(HALF);
      pos.set([p.x + w.x, p.y + w.y, p.z + w.z, p.x - w.x, p.y - w.y, p.z - w.z], i * 6);
    }
    geo.attributes.position.needsUpdate = true;
    geo.computeVertexNormals();
  }

  let W = 0, H = 0;
  function resize() {
    W = window.innerWidth; H = window.innerHeight;
    renderer.setSize(W, H, false); camera.aspect = W / H; camera.updateProjectionMatrix();
    mesh.scale.setScalar(Math.min(1, W / H / 1.25 + 0.3));
  }
  resize(); addEventListener('resize', resize);

  let sx = 0, st = 0; const t0 = performance.now();
  function frame() {
    const max = Math.max(1, document.documentElement.scrollHeight - H);
    const p = Math.min(1, scrollY / max);
    sx += (p - sx) * 0.06; st += (scrollY * 0.0016 - st) * 0.06;
    const t = reduce ? 0 : (performance.now() - t0) / 1000 * 0.7;
    build(t, reduce ? 0 : st);
    mesh.position.x = (sx - 0.5) * (reduce ? 0 : 2.2);
    mesh.rotation.z = -0.2 + sx * 0.35;
    renderer.render(scene, camera);
    if (!reduce && !document.hidden) requestAnimationFrame(frame);
  }
  frame();
  document.addEventListener('visibilitychange', () => { if (!document.hidden && !reduce) requestAnimationFrame(frame); });
})();
