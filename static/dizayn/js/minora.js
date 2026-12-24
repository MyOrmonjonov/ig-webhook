/* Javob minorasi - jonli 3D sahna (three.js).
   Model va yorug'lik: Blender (build/tower.py). Harakat: shu fayl.
   Har bir xabar bitta yo'ldan yuradi: karnay -> girdob -> halqalar -> spiral -> tortma -> javob | operator. */
import * as THREE from '../vendor/three.min.js';        // three.js 0.187, faqat kerakli qismlari
const { GLTFLoader } = THREE;

const { sin, cos, PI, min, max, abs, hypot, atan2, floor } = Math, TAU = PI * 2;
const clamp = (x, a = 0, b = 1) => min(b, max(a, x));
const ss = (a, b, x) => { x = clamp((x - a) / (b - a)); return x * x * (3 - 2 * x); };
const lerp = (a, b, t) => a + (b - a) * t;
const V = (x, y, z) => new THREE.Vector3(x, y, z);

/* ---------- ranglar (chiziqli emas, sRGB) ---------- */
export const RANG = { kobalt: '#0f2a9e', yorug: '#2a5be6', savol: '#ffab10', javob: '#078083', chinni: '#f3f6fc' };

/* AgX + yengil kontrast va to'yinganlik: Blender ko'rinishiga moslangan */
THREE.ShaderChunk.tonemapping_pars_fragment = THREE.ShaderChunk.tonemapping_pars_fragment.replace(
  'vec3 CustomToneMapping( vec3 color ) { return color; }', /* glsl */`
vec3 CustomToneMapping( vec3 color ) {
  const mat3 I = mat3(vec3(.856627153315983,.137318972929847,.11189821299995),vec3(.0951212405381588,.761241990602591,.0767994186031903),vec3(.0482516061458583,.101439036467562,.811302368396859));
  const mat3 O = mat3(vec3(1.1271005818144368,-.1413297634984383,-.14132976349843826),vec3(-.11060664309660323,1.157823702216272,-.11060664309660294),vec3(-.016493938717834573,-.016493938717834257,1.2519364065950405));
  color = I * ( LINEAR_SRGB_TO_LINEAR_REC2020 * ( color * toneMappingExposure ) );
  color = clamp( ( log2( max( color, 1e-10 ) ) + 12.47393 ) / 16.5, 0., 1. );
  color = agxDefaultContrastApprox( color );
  color = pow( max( color, 0. ), vec3( 1.2 ) );
  float l = dot( color, vec3( .2126, .7152, .0722 ) );
  color = l + 1.10 * ( color - l );
  color = pow( max( vec3( 0. ), O * color ), vec3( 2.2 ) );
  return clamp( LINEAR_REC2020_TO_LINEAR_SRGB * color, 0., 1. );
}`);

/* ---------- yo'l: uzunlik bo'yicha o'qiladigan siniq chiziq ---------- */
class Yol {
  constructor(p) {
    this.p = p; this.s = [0];
    for (let i = 1; i < p.length; i++) this.s.push(this.s[i - 1] + hypot(p[i][0] - p[i - 1][0], p[i][1] - p[i - 1][1], p[i][2] - p[i - 1][2]));
    this.L = this.s[p.length - 1];
  }
  i(s) { const a = this.s; let lo = 0, hi = a.length - 2; while (lo < hi) { const m = (lo + hi + 1) >> 1; a[m] <= s ? lo = m : hi = m - 1; } return lo; }
  at(s, out, tan) {
    s = clamp(s, 0, this.L); const i = this.i(s), a = this.p[i], b = this.p[i + 1], f = (s - this.s[i]) / (this.s[i + 1] - this.s[i] || 1);
    out.set(lerp(a[0], b[0], f), lerp(a[1], b[1], f), lerp(a[2], b[2], f));
    if (tan) tan.set(b[0] - a[0], b[1] - a[1], b[2] - a[2]).normalize();
    return out;
  }
}
const bez = (a, b, c, d, t, o) => { const u = 1 - t, x = u * u * u, y = 3 * u * u * t, z = 3 * u * t * t, w = t * t * t; return o.set(a.x * x + b.x * y + c.x * z + d.x * w, a.y * x + b.y * y + c.y * z + d.y * w, a.z * x + b.z * y + c.z * z + d.z * w); };
const rnd = (i, k = 0) => { const x = sin(i * 127.1 + k * 311.7) * 43758.5453; return x - floor(x); };

/* ---------- modelni yuklash (jarayon ko'rsatkichi bilan) ---------- */
async function yukla(url, total, onP) {
  const r = await fetch(url); if (!r.ok) throw new Error('model ' + r.status);
  if (!r.body) return r.arrayBuffer();
  const rd = r.body.getReader(), parts = []; let n = 0;
  for (;;) { const { done, value } = await rd.read(); if (done) break; parts.push(value); n += value.length; onP?.(min(1, n / total)); }
  const u = new Uint8Array(n); let o = 0; for (const p of parts) { u.set(p, o); o += p.length; }
  return u.buffer;
}

/* minora.png ichida Blender'dan chiqqan minora.glb yotadi (yoʻqotishsiz, 6 barobar kichik; build/quti.py). Qaytib asl holiga keltiriladi. */
async function quti(buf) {
  const d = new DataView(buf), idat = []; let o = 8, W = 0, H = 0;
  while (o < buf.byteLength) { const n = d.getUint32(o), t = d.getUint32(o + 4); if (t === 0x49484452) { W = d.getUint32(o + 8); H = d.getUint32(o + 12); } else if (t === 0x49444154) idat.push(new Uint8Array(buf, o + 8, n)); o += 12 + n; }
  const raw = new Uint8Array(await new Response(new Blob(idat).stream().pipeThrough(new DecompressionStream('deflate'))).arrayBuffer()), R = W * 3, all = new Uint8Array(R * H);
  for (let y = 0; y < H; y++) all.set(raw.subarray(y * (R + 1) + 1, (y + 1) * (R + 1)), y * R);
  const v = new DataView(all.buffer), len = v.getUint32(0, true), bo = v.getUint32(4, true), hl = v.getUint32(8, true), qism = JSON.parse(new TextDecoder().decode(all.subarray(12, 12 + hl))), glb = all.slice(12 + hl, 12 + hl + len);
  for (const [of, n, sz, st] of qism) {
    const src = glb.slice(bo + of, bo + of + n), cnt = n / sz, k = (st || sz) / sz, rows = cnt / k, Tur = sz === 4 ? Uint32Array : sz === 2 ? Uint16Array : Uint8Array, r = new Tur(cnt);
    for (let c = 0; c < k; c++) { let p = 0; for (let y = 0; y < rows; y++) { const i = c * rows + y; let x = src[i]; for (let b = 1; b < sz; b++) x += src[b * cnt + i] * 2 ** (8 * b); r[y * k + c] = p + x; p = r[y * k + c]; } }
    glb.set(new Uint8Array(r.buffer), bo + of);
  }
  return glb.buffer;
}

export async function minora({ canvas, base = 'assets/', bytes = 582614, onProgress, sifat = 'yuqori' }) {
  const low = sifat !== 'yuqori';
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
  renderer.toneMapping = THREE.CustomToneMapping; renderer.toneMappingExposure = 1.62;
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFShadowMap;
  const scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(26, 1, 1, 220);

  const [buf, tex] = await Promise.all([yukla(base + 'minora.png', bytes, onProgress).then(quti), new THREE.TextureLoader().loadAsync(base + 'naqsh.png')]);
  const gltf = await new GLTFLoader().parseAsync(buf, '');
  const G = {}, X = gltf.parser.json.extras;
  gltf.scene.traverse(o => {                              // siqilgan (int16) nuqtalarni oʻz oʻlchamiga qaytarish
    if (!o.isMesh) return; const g = o.geometry, a = g.attributes.position, f = new Float32Array(a.count * 3), k = o.scale.x, t = o.position;
    for (let i = 0; i < a.count; i++) { f[i * 3] = a.getX(i) * k + t.x; f[i * 3 + 1] = a.getY(i) * k + t.y; f[i * 3 + 2] = a.getZ(i) * k + t.z; }
    g.setAttribute('position', new THREE.BufferAttribute(f, 3)); const u = g.attributes.uv;
    if (u) { const e = new Float32Array(u.count * 2); for (let i = 0; i < u.count; i++) { e[i * 2] = u.getX(i) * X.uvk; e[i * 2 + 1] = u.getY(i) * X.uvk; } g.setAttribute('uv', new THREE.BufferAttribute(e, 2)); }
    g.computeBoundingSphere(); g.computeBoundingBox(); G[o.name] = g;
  });
  tex.colorSpace = THREE.SRGBColorSpace; tex.wrapS = THREE.RepeatWrapping; tex.flipY = false; tex.anisotropy = min(8, renderer.capabilities.getMaxAnisotropy());

  /* ---------- akslanish muhiti: studiya panellari ---------- */
  {
    const s = new THREE.Scene(), M = (c, k) => new THREE.MeshBasicMaterial({ color: new THREE.Color(c).multiplyScalar(k), side: THREE.DoubleSide });
    const sky = new THREE.Mesh(new THREE.SphereGeometry(40, 32, 20), new THREE.ShaderMaterial({ side: THREE.BackSide,
      vertexShader: 'varying vec3 p;void main(){p=normalize(position);gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
      fragmentShader: 'varying vec3 p;void main(){vec3 a=vec3(.018,.045,.34),b=vec3(.05,.11,.42),c=vec3(.03,.06,.26);gl_FragColor=vec4(p.y<0.?mix(b,a,min(1.,-p.y*2.)):mix(b,c,p.y),1.);}' }));
    s.add(sky);
    const pan = (w, h, x, y, z, c, k) => { const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), M(c, k)); m.position.set(x, y, z); m.lookAt(0, 0, 0); s.add(m); };
    pan(20, 11, 0, 22, -2, '#e9f0ff', 5.2); pan(9, 15, -17, 9, 16, '#fff1dc', 8.5); pan(3.2, 22, -23, 3, -4, '#dfe9ff', 6); pan(6, 20, 20, 5, -13, '#cfe0ff', 6.5); pan(2.2, 16, 22, 4, 13, '#ffffff', 5); pan(26, 1.6, 0, 1.4, 26, '#bcd0ff', 1.6);
    const pm = new THREE.PMREMGenerator(renderer); scene.environment = pm.fromScene(s, .012, .1, 100).texture; pm.dispose();
  }

  /* ---------- nurlar ---------- */
  const key = new THREE.DirectionalLight('#fff0db', 3.25); key.position.set(-15, 30, 19); key.castShadow = true;
  const S = key.shadow; S.mapSize.setScalar(low ? 1024 : 2048); S.camera.left = -10.5; S.camera.right = 10.5; S.camera.top = 10.5; S.camera.bottom = -9; S.camera.near = 8; S.camera.far = 60; S.bias = -.0006; S.normalBias = .02; S.radius = low ? 5 : 9;
  key.target.position.set(0, 4.4, 0); scene.add(key, key.target);

  /* ---------- materiallar ---------- */
  const std = o => new THREE.MeshStandardMaterial(o);
  const pishgan = (m, metal, floorFx) => {           // Blender'da hisoblangan yorug'lik nuqtalarda yozilgan
    m.onBeforeCompile = s => {
      s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nattribute vec4 _bake;varying vec3 vBk;varying vec3 vWp;').replace('#include <begin_vertex>', `#include <begin_vertex>\nvBk=_bake.rgb*_bake.rgb*${X.bscale.toFixed(3)};vWp=(modelMatrix*vec4(position,1.)).xyz;`);
      s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec3 vBk;varying vec3 vWp;')
        .replace('#include <lights_fragment_maps>', `#include <lights_fragment_maps>
          float bk=dot(vBk,vec3(.3,.3,.4));float oc=${metal ? 'mix(.22,1.,smoothstep(.02,.5,bk))' : 'smoothstep(-.05,.42,bk)'};
          iblIrradiance=vBk*PI*1.06;radiance*=oc;${floorFx ? '' : ''}`);
      if (floorFx) s.fragmentShader = s.fragmentShader.replace('#include <opaque_fragment>', `float rr=length(vWp.xz*vec2(1.,1.));outgoingLight*=mix(1.,.36,smoothstep(3.5,17.,rr));diffuseColor.a*=1.-smoothstep(10.,24.,rr);\n#include <opaque_fragment>`);
    }; return m;
  };
  const mPor = pishgan(std({ map: tex, roughness: .17, envMapIntensity: 1 })), mGold = pishgan(std({ color: '#ffc673', metalness: 1, roughness: .2, envMapIntensity: 1.75 }), true);
  const mFloor = pishgan(std({ color: '#1332a6', roughness: .46, transparent: true, envMapIntensity: .35 }), false, true);
  const dPor = std({ map: tex, roughness: .17, envMapIntensity: .92 }), dGold = std({ color: '#ffc673', metalness: 1, roughness: .19, envMapIntensity: 1.7 });
  const tBody = std({ color: '#ffffff', roughness: .15, envMapIntensity: 1 }); tBody.onBeforeCompile = s => { s.fragmentShader = s.fragmentShader.replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\ntotalEmissiveRadiance+=vColor.rgb*.26;'); };
  const tMark = std({ color: '#fbfcff', roughness: .3, envMapIntensity: 1 });

  const add = (geo, mat, o = {}) => { const m = new THREE.Mesh(geo, mat); m.castShadow = o.cast !== false; m.receiveShadow = o.recv !== false; (o.to || scene).add(m); return m; };
  const inst = (geo, mat, n, o = {}) => { const m = new THREE.InstancedMesh(geo, mat, n); m.instanceMatrix.setUsage(THREE.DynamicDrawUsage); m.frustumCulled = false; m.castShadow = o.cast !== false; m.receiveShadow = o.recv !== false; (o.to || scene).add(m); return m; };

  /* fon: minora ortidagi yorug'lik doirasi */
  const bg = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({ depthTest: false, depthWrite: false,
    uniforms: { c: { value: new THREE.Vector2(.5, .5) }, a: { value: 1 }, A: { value: new THREE.Color('#2148c0') }, B: { value: new THREE.Color('#0a1a68') } },
    vertexShader: 'varying vec2 u;void main(){u=uv;gl_Position=vec4(position.xy,1.,1.);}',
    fragmentShader: `varying vec2 u;uniform vec2 c;uniform float a;uniform vec3 A,B;
      void main(){vec2 d=(u-c)*vec2(a,1.);d/=max(1.,a*.72);float r=length(d*vec2(1.,.92));gl_FragColor=vec4(mix(A,B,smoothstep(.02,.98,r)),1.);
      #include <tonemapping_fragment>
      #include <colorspace_fragment>
      gl_FragColor.rgb+=(fract(sin(dot(gl_FragCoord.xy,vec2(12.9898,78.233)))*43758.5453)-.5)/255.;}` }));
  bg.renderOrder = -10; bg.frustumCulled = false; scene.add(bg);

  const fl = add(G.floor, mFloor, { cast: false }); fl.renderOrder = -5;
  add(G.st_p, mPor); add(G.st_g, mGold, { recv: false }); add(G.st_l, mGold, { cast: false, recv: false });

  /* ---------- shkaf va tortmalar ---------- */
  const drum = new THREE.Group(); scene.add(drum);
  add(G.drum_p, pishgan(std({ map: tex, roughness: .17 })), { to: drum }); add(G.drum_g, pishgan(std({ color: '#ffc673', metalness: 1, roughness: .2, envMapIntensity: 1.75 }), true), { to: drum, cast: false });
  const D = X.drum, nD = D.rows * D.cols, dw = inst(G.drawer, dPor, nD, { to: drum, cast: false }), kn = inst(G.knob, dGold, nD, { to: drum, cast: false });
  const mt = new THREE.Matrix4(), mr = new THREE.Matrix4(), col = new THREE.Color();
  const putDrawer = (r, c, open) => { mr.makeRotationY(TAU * c / D.cols); mt.makeTranslation(open, D.z0 + r * D.pitch, 0).premultiply(mr); dw.setMatrixAt(r * D.cols + c, mt); kn.setMatrixAt(r * D.cols + c, mt); };
  for (let r = 0; r < D.rows; r++) for (let c = 0; c < D.cols; c++) { putDrawer(r, c, 0); const k = X.rows[r], l = clamp((k[0] + k[1] + k[2]) / 3 / .4, .35, 1.1); dw.setColorAt(r * D.cols + c, col.setScalar(l)); }
  let ochiq = new Map();

  /* ---------- halqalar ---------- */
  const ring = [[[G.ring1, dGold]], [[G.ring2_p, dPor], [G.ring2_g, dGold]], [[G.ring3, dGold]]].map((a, i) => {
    const pre = new THREE.Group(), til = new THREE.Group(), sp = new THREE.Group(); pre.position.y = X.ring; til.rotation.x = [.44, -.62, .86][i]; scene.add(pre); pre.add(til); til.add(sp);
    a.forEach(([g, m]) => add(g, m, { to: sp })); return { pre, sp };
  });
  const glow = new THREE.Sprite(new THREE.SpriteMaterial({ map: nurTex(), color: '#bfe6ff', blending: THREE.AdditiveBlending, depthWrite: false, transparent: true, opacity: 0, toneMapped: false })); glow.position.y = X.ring; glow.scale.setScalar(3.4); scene.add(glow);

  /* ---------- qo'ng'iroq ---------- */
  const bell = new THREE.Group(); bell.position.set(...X.stn); scene.add(bell);
  const bDome = add(G.bell, dGold, { to: bell }), bBtn = add(G.bellbtn, dPor, { to: bell }); add(G.bellbase, dPor, { to: bell });
  const tolqin = [0, 1, 2].map(() => { const m = new THREE.Mesh(new THREE.RingGeometry(.94, 1, 80), new THREE.MeshBasicMaterial({ color: '#ffe2ad', transparent: true, opacity: 0, side: THREE.DoubleSide, depthWrite: false, toneMapped: false })); m.rotation.x = -PI / 2; m.position.y = .62; bell.add(m); return m; });

  /* ---------- 24 soat bloklari ---------- */
  renderer.localClippingEnabled = true; const dSoat = dPor.clone(); dSoat.clippingPlanes = [new THREE.Plane(V(0, 1, 0), 0)]; dSoat.clipShadows = true;
  const hr = inst(G.hour, dSoat, 24), hH = new Float32Array(24), hT = new Float32Array(24); let hV = 0;
  const hAng = h => (190 - 15 * h) * PI / 180;
  const cW = new THREE.Color('#ffffff'), cP = new THREE.Color('#ffb43a');
  const soat = { v: new Array(24).fill(.4), peak: 21, hover: -1 };

  /* ---------- xabarlar ---------- */
  const SL = new Yol(X.slide), RL = new Yol(X.rail), HN = X.horns.map(h => new Yol(h));
  const N = 42, TAUK = 1.05, T = N * TAUK, vS = 1.36, UP = .30;
  const front = (() => { let r = 0; for (let i = 1; i < SL.p.length; i++) { const a = SL.p[i - 1], b = SL.p[i]; if (a[0] < 0 && b[0] >= 0 && b[2] > 0) r = SL.s[i]; } return r; })();
  const branch = (() => { let b = 0, d = 9; SL.p.forEach((p, i) => { const e = hypot(p[0] - X.rail[0][0], p[2] - X.rail[0][2]); if (SL.s[i] > front && e < d) { d = e; b = SL.s[i]; } }); return b; })();
  const tA = 4.3, tH = tA + .95, tV = tH + 2.35, tD = tV + 1.15, tF = tD + front / vS, tB = tD + branch / vS, tE = tD + SL.L / vS;
  const end = SL.p[SL.p.length - 1], aE = atan2(-end[2], end[0]), Rg = X.groove[0], yG = X.groove[1] + UP, arc = 3.62, tC = tE + arc * Rg / vS, tO = tC + 3.6;
  const tR = tB + RL.L / vS, KUT = 2.9;                  // operator yonida kutish
  const kanal = Array.from({ length: N }, (_, k) => { const r = rnd(k, 5); return r < .42 ? 0 : r < .68 ? 1 : r < .84 ? 2 : 3; });
  const yoldan = new Int8Array(N).fill(-1);              // 0 = javob topildi, 1 = operatorga
  const body = inst(G.tok_b, tBody, N), band = inst(G.tok_g, dGold, N, { cast: false }), mq = inst(G.tok_mq, tMark, N, { cast: false }), ma = inst(G.tok_ma, tMark, N, { cast: false });
  const cQ = new THREE.Color(RANG.savol), cA = new THREE.Color(RANG.javob); for (let i = 0; i < N; i++) body.setColorAt(i, cQ);
  let ai = true, seqB = 7;
  const p = V(), tn = V(), ou = V(), ux = V(), uy = V(), uz = V(), a0 = V(), a1 = V(), a2 = V(), a3 = V(), qA = new THREE.Quaternion(), qB = new THREE.Quaternion(), qC = new THREE.Quaternion(), scl = V(), M = new THREE.Matrix4(), M0 = new THREE.Matrix4().makeScale(0, 0, 0), YY = V(0, 1, 0), camQ = new THREE.Quaternion();
  const basis = (t, o, q) => { ux.copy(t).normalize(); uz.copy(o).addScaledVector(ux, -o.dot(ux)).normalize(); uy.crossVectors(uz, ux); M.makeBasis(ux, uy, uz); return q.setFromRotationMatrix(M); };
  const spin = (q, a) => q.multiply(qC.setFromAxisAngle(YY, a));
  const face = (q, k, t, amp = .42) => { q.copy(camQ); spin(q, sin(t * .9 + k) * amp); return q.multiply(qC.setFromAxisAngle(V(0, 0, 1), sin(t * .7 + k * 2.1) * .16)); };

  const KEL = [[11, .6, -1], [4, 1.6, 0], [2, 2.6, 0], [-4, 2, 0]];      // xabarlar qaysi tomondan uchib keladi (matn ustidan oʻtmasin)
  /* bitta xabarning t-soniyadagi holati: joy, burilish, masshtab, javobmi */
  function token(k, t, out) {
    let s = 1, ans = false, vis = true; const q = out.q, h = kanal[k], H = HN[h];
    if (t < tA) {                                        // havoda, karnay tomon
      H.at(0, a3); H.at(.5, a2); a2.subVectors(a3, a2).normalize();
      const u = t / tA, e = u * u * (1.35 - .35 * u), d = 11 + rnd(k, 1) * 5;
      a0.copy(a3).addScaledVector(a2, d * .7).add(V(KEL[h][0] + (rnd(k, 2) - .5) * 5, KEL[h][1] + rnd(k, 3) * 3, KEL[h][2] + (rnd(k, 4) - .5) * 4));
      a1.lerpVectors(a0, a3, .45).add(V((rnd(k, 6) - .5) * 5, 1.4, (rnd(k, 7) - .5) * 4)); a2.multiplyScalar(2.6).add(a3);
      bez(a0, a1, a2, a3, e, p); p.y += sin(t * 1.7 + k) * .12 * (1 - e); face(q, k, t); s = ss(0, .12, u) * lerp(1.25, .95, ss(.75, 1, u));
    } else if (t < tH) {                                 // karnay ichida
      const u = (t - tA) / (tH - tA); H.at(u * H.L, p); ou.set(p.x, 0, p.z); tn.set(p.z, 0, -p.x); basis(tn, ou, qA); face(q, k, t); q.slerp(qA, ss(0, .9, u)); s = lerp(.95, .72, ss(0, .4, u));
    } else if (t < tV) {                                 // girdob
      const u = (t - tH) / (tV - tH); H.at(H.L, a0); const an0 = atan2(-a0.z, a0.x), r0 = hypot(a0.x, a0.z), r = lerp(r0, .02, ss(-.35, 1, u) * 1.0 - (1 - u) * ss(-.35, 1, 0)), an = an0 + TAU * 1.75 * (u * .55 + u * u * .45);
      const F = X.fun, A = (F.zt - F.zb) / (1 / F.H - 1 / F.R), rr = max(r, .24), yb = F.zt - A * (1 / rr - 1 / F.R);
      p.set(r * cos(an), lerp(a0.y, yb + .27, ss(0, .25, u)), -r * sin(an)); tn.set(-sin(an), 0, -cos(an)); ou.set(cos(an), .55 * ss(0, .3, u), -sin(an)); basis(tn, ou, q); s = lerp(.72, .86, u);
    } else if (t < tD) {                                 // halqalar orqali tushish
      const u = (t - tV) / (tD - tV), y0 = X.fun.zt - (X.fun.zt - X.fun.zb) / (1 / X.fun.H - 1 / X.fun.R) * (1 / .24 - 1 / X.fun.R) + .27, y1 = SL.p[0][1] + UP; const e = u < .5 ? .5 * (1 - (1 - 2 * u) ** 2) : .5 + .5 * (2 * u - 1) ** 2; p.set(0, lerp(y0, y1, e), 0);
      H.at(H.L, a0); const an1 = atan2(-a0.z, a0.x) + TAU * 1.75; SL.at(.05, a1, tn); const sl = tn.y, as = atan2(-tn.x, -tn.z), at = as + TAU * Math.ceil((an1 + PI * .8 - as) / TAU), an = an1 + (at - an1) * (1 - (1 - u) ** 2);
      tn.set(-sin(an), sl * u, -cos(an)); ou.set(cos(an), .55 * (1 - ss(0, .6, u)), -sin(an)); basis(tn, ou, q); s = lerp(.86, 1, u);
    } else {
      const ro = yoldan[k], sd = (t - tD) * vS;
      if (t < (ro === 1 ? tB : tE)) {                    // spiral
        SL.at(sd, p, tn); p.y += UP; ou.set(p.x, 0, p.z); if (sd < 2.2) { a0.set(-tn.z, 0, tn.x); ou.normalize().lerp(a0, 1 - ss(.6, 2.2, sd)); }
        basis(tn, ou, q);
        const d = t - tF;                                // tortma oldida
        if (ro === 0 && d > -.32) { const u = clamp((d + .32) / .78), e = u * u * (3 - 2 * u); spin(q, e * TAU); p.y += sin(u * PI) * .30; s = 1 + sin(u * PI) * .16; ans = e > .25; }
        if (ro === 1 && d > -.2 && d < .9) spin(q, sin((d + .2) * 17) * .42 * (1 - ss(.3, .9, d)));
      } else if (ro === 0) {
        ans = true;
        if (t < tC) { const an = aE + (t - tE) * vS / Rg; p.set(Rg * cos(an), lerp(end[1] + UP, yG, ss(0, .5, t - tE)), -Rg * sin(an)); tn.set(-sin(an), 0, -cos(an)); ou.set(p.x, 0, p.z); basis(tn, ou, q); }
        else {                                           // mijozga uchib ketadi
          const u = (t - tC) / (tO - tC), an = aE + arc; a0.set(Rg * cos(an), yG, -Rg * sin(an)); tn.set(-sin(an), 0, -cos(an)); ou.set(cos(an), 0, -sin(an));
          a1.copy(a0).addScaledVector(tn, 1.7).add(V(0, .25, 0)); a3.copy(a0).add(V(11 + rnd(k, 8) * 5, 4 + rnd(k, 9) * 7, 3 - rnd(k, 10) * 9)); a2.lerpVectors(a0, a3, .5).add(V(0, .2, 3));
          bez(a0, a1, a2, a3, u * u * (1.5 - .5 * u), p); basis(tn, ou, q); face(qB, k, t, .3); q.slerp(qB, ss(0, .35, u)); s = lerp(1, 1.3, ss(0, .5, u)) * (1 - ss(.9, 1, u)); vis = u < 1;
        }
      } else {                                           // operator tomon
        const kt = ai ? KUT : .55;
        if (t < tR) { RL.at((t - tB) * vS, p, tn); p.y += UP; ou.set(p.x, 0, p.z); a0.set(-tn.z, 0, tn.x); ou.normalize().lerp(a0, .6); basis(tn, ou, q); }
        else {
          const u = t - tR; RL.at(RL.L, a0, tn); a0.y += UP; const tepa = X.stn[1] + 1.17, e = clamp(u / .5), k2 = ss(.5, 1.0, u); a1.set(X.stn[0], tepa, X.stn[2]);
          if (u < kt + .55) {                             // tugma ustiga sakraydi, qoʻngʻiroq chalinadi, javobni kutadi
            p.lerpVectors(a0, a1, e); p.y += sin(e * PI) * .75 + k2 * (.34 + sin((u - 1) * 3.4) * .05 * ss(1, 1.6, u)); ou.set(-tn.z, 0, tn.x); basis(tn, ou, q); face(qB, 0, 0, 0); q.slerp(qB, ss(0, .8, e));
            const f = clamp((u - kt) / .5); if (f > 0) { spin(q, ss(0, 1, f) * TAU); ans = f > .3; p.y += sin(f * PI) * .3; } }
          else { ans = true; const w = (u - kt - .55) / 3.2; a3.set(-16 - rnd(k, 8) * 3, 6 + rnd(k, 9) * 5, 6); a2.set(-8, 2.4, 9); a1.y += .34; a0.copy(a1); a1.add(V(-1.2, .7, 1.4)); bez(a0, a1, a2, a3, w * w * (1.5 - .5 * w), p); face(q, k, t, .3); s = lerp(1, 1.3, ss(0, .5, w)) * (1 - ss(.9, 1, w)); vis = w < 1; }
        }
      }
    }
    out.p.copy(p); out.s = s; out.ans = ans; out.vis = vis && s > .01; return out;
  }

  /* ---------- kamera kadrlari: nishon, masofa, burchak, balandlik, siljish ---------- */
  const KADR = {
    // yer: [nishon y, x, z], r, az (gradus, 0 = old), el, fov, surilish [x,y] ekran ulushi
    gorizontal: [
      { t: [0, 5.55, 0], r: 38.5, az: -6, el: 13, f: 22, s: [.022, 0] },
      { t: [-.1, 9.9, 0], r: 19, az: -24, el: 26, f: 27, s: [.205, .0] },
      { t: [0, 3.5, 0], r: 16.6, az: 13, el: 9, f: 24, s: [-.19, -.015] },
      { t: [-3.0, 1.35, 2.6], r: 15, az: -38, el: 15, f: 27, s: [.15, .06] },
      { t: [0, 1.6, 0], r: 32, az: -14, el: 46, f: 24, s: [.17, -.02] },
      { t: [0, 5.4, 0], r: 59, az: 26, el: 10, f: 22, s: [0, .10] }],
    vertikal: [
      { t: [-.3, 5.7, 0], r: 60, az: -6, el: 13, f: 24, s: [0, -.045] },
      { t: [0, 10.1, 0], r: 31, az: -22, el: 25, f: 27, s: [0, .15] },
      { t: [0, 3.6, 0], r: 25, az: 12, el: 8, f: 25, s: [0, .15] },
      { t: [-3.6, 1.3, 3.0], r: 25, az: -34, el: 16, f: 26, s: [0, .15] },
      { t: [0, 1.5, 0], r: 48, az: -14, el: 50, f: 25, s: [0, .15] },
      { t: [0, 5.6, 0], r: 52, az: 24, el: 9, f: 24, s: [0, .1] }],
    ai: [{ t: [-.6, 5.75, 0], r: 38, az: -18, el: 12, f: 24, s: [.13, 0] }],
    soat: [{ t: [0, 1.0, .6], r: 26, az: -10, el: 55, f: 25, s: [.12, -.01] }],
    sho: [{ t: [0, 8.8, 0], r: 13, az: 40, el: 82, f: 38, s: [0, 0] }]
  };
  const mix = (A, B, t) => ({ t: A.t.map((x, i) => lerp(x, B.t[i], t)), r: lerp(A.r, B.r, t), az: lerp(A.az, B.az, t), el: lerp(A.el, B.el, t), f: lerp(A.f, B.f, t), s: A.s.map((x, i) => lerp(x, B.s[i], t)) });
  let W = 1, HH = 1, dpr = 1, dprMax = 1, kad = 'gorizontal';
  const st = { p: 0, pT: 0, mx: 0, my: 0, mxT: 0, myT: 0, dive: 0, set: 'sahna', now: 0, still: false };
  function shot() {
    const set = st.set === 'sahna' ? KADR[kad] : KADR[st.set], q = clamp(st.p, 0, set.length - 1), i = min(floor(q), max(0, set.length - 2)), f = set.length > 1 ? q - i : 0;
    let c = set.length > 1 ? mix(set[i], set[i + 1], ss(.36, .94, f)) : { ...set[0], t: [...set[0].t], s: [...set[0].s] };
    if (st.set !== 'sahna') { const a = W / HH, k = clamp((1.7 - a) / .8); c.s[0] *= 1 - k; c.r *= 1 + k * (st.set === 'ai' ? .12 : .34); c.s[1] = (st.set === 'ai' ? -.03 : -.03) * k; }
    else if (kad === 'gorizontal') { const k = max(0, 1.6 - W / HH); c.r *= 1 + k * .95; c.s[0] *= 1 + k * .9; const past = clamp((840 - HH) / 300) * ss(4.4, 5, q); c.r *= 1 + .38 * past; c.s[1] += .06 * past; }
    if (st.dive > 0) { const d = KADR.sho[0], e = ss(0, .62, st.dive); c = mix(c, d, e); c.r = lerp(c.r, 1.6, ss(.45, 1, st.dive) ** 1.6); c.f = lerp(c.f, 62, ss(.45, 1, st.dive)); }
    return c;
  }
  function kamera() {
    const c = shot(), az = (c.az + st.mx * 7 + sin(st.now * .16) * 1.6) * PI / 180, el = clamp(c.el - st.my * 4, -4, 88) * PI / 180;
    cam.position.set(c.t[0] + c.r * sin(az) * cos(el), c.t[1] + c.r * sin(el), c.t[2] + c.r * cos(az) * cos(el));
    cam.lookAt(c.t[0], c.t[1], c.t[2]); cam.fov = c.f; cam.aspect = W / HH;
    cam.setViewOffset(W, HH, -c.s[0] * W, -c.s[1] * HH * -1, W, HH); cam.updateProjectionMatrix(); cam.updateMatrixWorld(); camQ.copy(cam.quaternion);
    a0.set(0, 6.2, 0).project(cam); bg.material.uniforms.c.value.set(a0.x * .5 + .5, a0.y * .5 + .5); bg.material.uniforms.a.value = W / HH;
  }

  const O = { p: V(), q: new THREE.Quaternion(), s: 1, ans: false, vis: true };
  function kadr(now, dt) {
    st.now = now;
    const k1 = 1 - Math.exp(-dt * 5.2), k2 = 1 - Math.exp(-dt * 3.2);
    st.p += (st.pT - st.p) * k1; st.mx += (st.mxT - st.mx) * k2; st.my += (st.myT - st.my) * k2; kamera();
    const dphi = now * .045; drum.rotation.y = dphi;

    /* tortmalar: har bir xabar o'tganda bittasi ochiladi */
    const e0 = floor((now - tF) / TAUK), yangi = new Map();
    for (let e = e0 - 1; e <= e0 + 1; e++) {
      const g = e * TAUK + tF, d = now - g, o = ss(-.52, -.12, d) * (1 - ss(.28, .85, d)); if (o <= 0 || !ai) continue;
      const c = ((Math.round((g * .045 * -1 - PI / 2) / (TAU / D.cols) * 1) % D.cols) + D.cols) % D.cols, r = 4 + (((e * 7) % 3 + 3) % 3 === 1 ? 1 : 0); yangi.set(r * D.cols + c, o * .5);
    }
    if (yangi.size || ochiq.size) { for (const i of ochiq.keys()) if (!yangi.has(i)) putDrawer(floor(i / D.cols), i % D.cols, 0); for (const [i, o] of yangi) putDrawer(floor(i / D.cols), i % D.cols, o); dw.instanceMatrix.needsUpdate = kn.instanceMatrix.needsUpdate = true; ochiq = yangi; }

    /* halqalar */
    let puls = 0; const tz = tV + (tD - tV) * .5; for (let k = 0; k < 1; k++) { let d = ((now - tz) % TAUK + TAUK) % TAUK; d = min(d, TAUK - d); puls = Math.exp(-d * d * 60); }
    const av = ai ? 1 : .12; ring.forEach((r, i) => { r.pre.rotation.y = now * [.55, -.42, .8][i] * (ai ? 1 : .25) + i; r.sp.rotation.y = now * [.3, .5, -.9][i] * (ai ? 1 : .25); }); glow.material.opacity = (.10 + puls * .5) * av;

    /* xabarlar */
    for (let k = 0; k < N; k++) {
      let t = (((now - k * TAUK) % T) + T) % T;
      if (t < tF - .4) yoldan[k] = -1; else if (yoldan[k] < 0) yoldan[k] = ai ? (k % seqB === 3 ? 1 : 0) : 1;
      token(k, t, O);
      if (!O.vis) { body.setMatrixAt(k, M0); band.setMatrixAt(k, M0); mq.setMatrixAt(k, M0); ma.setMatrixAt(k, M0); continue; }
      M.compose(O.p, O.q, scl.setScalar(O.s * 1.06)); body.setMatrixAt(k, M); band.setMatrixAt(k, M); mq.setMatrixAt(k, O.ans ? M0 : M); ma.setMatrixAt(k, O.ans ? M : M0); body.setColorAt(k, O.ans ? cA : cQ);
    }
    body.instanceMatrix.needsUpdate = band.instanceMatrix.needsUpdate = mq.instanceMatrix.needsUpdate = ma.instanceMatrix.needsUpdate = body.instanceColor.needsUpdate = true;

    /* qo'ng'iroq: xabar yetib kelganda jiringlaydi */
    let b = 99; for (let k = 0; k < N; k++) if (yoldan[k] === 1) { const t = (((now - k * TAUK) % T) + T) % T, d = t - tR - .49; if (d >= 0 && d < b) b = d; }
    const sh = b < 3 ? Math.exp(-b * 2.6) : 0; bDome.rotation.z = sin(b * 34) * .055 * sh; bBtn.position.y = -.07 * (b < .5 ? sin(clamp(b / .22) * PI) : 0);
    tolqin.forEach((m, i) => { const u = (b - i * .22) / 1.15; if (u > 0 && u < 1) { m.scale.setScalar(.75 + (1 - (1 - u) ** 2) * 1.9); m.material.opacity = (1 - u) ** 1.5 * .95; } else m.material.opacity = 0; });

    /* soatlar */
    hV += ((st.set === 'soat' ? 1 : st.set === 'sahna' ? 1 - ss(.35, .75, abs(st.pT - 4)) : 0) - hV) * (1 - Math.exp(-dt * 2.6));
    for (let i = 0; i < 24; i++) { hT[i] = soat.v[i] * 3.1 * ss(i * .02, .5 + i * .02, hV); hH[i] += (hT[i] - hH[i]) * (1 - Math.exp(-dt * 7)); mr.makeRotationY(hAng(i)); mt.makeTranslation(0, X.hour + hH[i], 0).premultiply(mr); hr.setMatrixAt(i, mt); hr.setColorAt(i, col.copy(i === soat.peak || i === soat.hover ? cP : cW).lerp(cW, i === soat.hover ? 0 : 1 - hV)); }
    hr.instanceMatrix.needsUpdate = hr.instanceColor.needsUpdate = true;
  }

  /* ---------- o'lcham, sikl, tezlikka moslashuv ---------- */
  function resize(w, h) {
    if (!w || !h) return; W = w; HH = h; kad = w / h < .92 ? 'vertikal' : 'gorizontal'; dprMax = min(window.devicePixelRatio || 1, low ? 1.6 : 2); if (!dpr0) { dpr = dprMax; dpr0 = 1; } dpr = min(dpr, dprMax);
    renderer.setPixelRatio(dpr); renderer.setSize(w, h, false);
  }
  let dpr0 = 0, raf = 0, last = 0, clock = 26, acc = 0, cnt = 0, fr = 0;
  function loop(ts) {
    raf = requestAnimationFrame(loop); const dt = min(.05, (ts - last) / 1000 || .016); last = ts; clock += dt; fr++;
    renderer.shadowMap.autoUpdate = !low || fr % 2 === 0; kadr(clock, dt); renderer.render(scene, cam); api.onFrame?.();
    acc += dt; if (++cnt === 50) { const ms = acc / cnt * 1000; if (ms > 25 && dpr > .85) { dpr = max(.85, dpr * .82); renderer.setPixelRatio(dpr); renderer.setSize(W, HH, false); } acc = cnt = 0; }
  }
  const api = {
    renderer, scene, cam, X, N, resize, st, soat, kadr, body,
    start() { if (!raf) { last = performance.now(); raf = requestAnimationFrame(loop); } }, stop() { cancelAnimationFrame(raf); raf = 0; },
    get running() { return !!raf; },
    draw(now = clock, jump) { if (jump) { st.p = st.pT; st.mx = st.mxT; st.my = st.myT; } kadr(now, jump ? 9 : .016); renderer.render(scene, cam); api.onFrame?.(); },
    warm(now) { clock = now; for (let k = 0; k < N; k++) yoldan[k] = -1; }, get clock() { return clock; },
    ai(v) { ai = v; }, get aiOn() { return ai; },
    project(x, y, z) { a0.set(x, y, z).project(cam); return [(a0.x * .5 + .5) * W, (-a0.y * .5 + .5) * HH, a0.z < 1]; },
    karnay(i) { const h = X.horns[i][0]; return h; },
    soatJoy(i, up = .35) { const a = hAng(i); return [4.1 * cos(a), X.hour + hH[i] + up, -4.1 * sin(a)]; }, hAng
  };
  return api;
}

function nurTex() {
  const c = document.createElement('canvas'); c.width = c.height = 128; const g = c.getContext('2d'), r = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  r.addColorStop(0, 'rgba(255,255,255,.95)'); r.addColorStop(.18, 'rgba(210,236,255,.45)'); r.addColorStop(.5, 'rgba(150,200,255,.10)'); r.addColorStop(1, 'rgba(120,180,255,0)'); g.fillStyle = r; g.fillRect(0, 0, 128, 128);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
}
