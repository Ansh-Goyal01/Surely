/* Surely sky: raymarched cloud sea at golden hour (WebGL1).
   Ported from handoff/surely-story/sky.js. The shader source is byte-for-byte; the class gains destroy(). */
const VERT = 'attribute vec2 p;void main(){gl_Position=vec4(p,0.,1.);}';
const FRAG = `
precision highp float;
uniform vec2 uRes;
uniform float uTime;
uniform float uDepth;
uniform float uDusk;
uniform sampler2D uNoise;

float noise(in vec3 x){
  vec3 p=floor(x); vec3 f=fract(x); f=f*f*(3.0-2.0*f);
  vec2 uv=(p.xy+vec2(37.0,239.0)*p.z)+f.xy;
  vec2 rg=texture2D(uNoise,(uv+0.5)/256.0,-100.0).yx;
  return mix(rg.x,rg.y,f.z);
}
float map(in vec3 p, int oct){
  vec3 q=p-vec3(0.0,0.1,1.0)*uTime*0.22;
  float g=0.5+0.5*noise(q*0.3);
  float f;
  f =0.50000*noise(q); q=q*2.02;
  f+=0.25000*noise(q); q=q*2.23;
  f+=0.12500*noise(q); q=q*2.41;
  if(oct>3){ f+=0.06250*noise(q); q=q*2.62; f+=0.03125*noise(q); }
  f=mix(f*0.1-0.5,f,g*g);
  return 1.5*f-0.5-p.y;
}
vec3 sunDir(){ return normalize(vec3(-0.45,mix(0.075,0.0,uDusk),1.0)); }
vec3 skyCol(vec3 rd, float disk){
  vec3 sd=sunDir();
  float y=max(rd.y,-0.05);
  vec3 hor=mix(vec3(1.00,0.66,0.40),vec3(0.62,0.26,0.30),uDusk);
  vec3 mid=mix(vec3(0.78,0.38,0.42),vec3(0.24,0.12,0.24),uDusk);
  vec3 zen=mix(vec3(0.20,0.14,0.32),vec3(0.05,0.05,0.13),uDusk);
  vec3 c=mix(hor,mid,smoothstep(0.0,0.12,y));
  c=mix(c,zen,smoothstep(0.08,0.55,y));
  float s=clamp(dot(rd,sd),0.0,1.0);
  c+=vec3(1.0,0.55,0.25)*pow(s,6.0)*0.35*(1.0-uDusk*0.6);
  c+=vec3(1.0,0.80,0.55)*pow(s,48.0)*0.32*(1.0-uDusk)*disk;
  c+=vec3(1.0,0.95,0.82)*smoothstep(0.99955,0.99975,s)*2.2*(1.0-uDusk)*disk;
  return c;
}
vec4 raymarch(vec3 ro, vec3 rd, vec3 bg, float jitter){
  vec4 sum=vec4(0.0);
  vec3 sd=sunDir();
  float tmin=0.0, tmax=60.0;
  float top=0.9, bot=-2.0;
  if(rd.y<0.0){ tmin=max(0.0,(top-ro.y)/rd.y); tmax=min(tmax,(bot-ro.y)/rd.y); }
  else { if(ro.y>top) return sum; tmax=min(tmax,(top-ro.y)/max(rd.y,1e-3)); }
  float t=tmin+0.1*jitter;
  for(int i=0;i<70;i++){
    vec3 pos=ro+t*rd;
    if(sum.a>0.985||t>tmax) break;
    int oct = t<14.0 ? 5 : 3;
    float den=map(pos,oct);
    if(den>0.01){
      float dif=clamp((den-map(pos+0.3*sd,3))/0.6,0.0,1.0);
      vec3 sunc=mix(vec3(1.0,0.60,0.32),vec3(0.95,0.40,0.42),uDusk)*mix(1.9,0.7,uDusk);
      vec3 amb=mix(vec3(0.50,0.38,0.52),vec3(0.16,0.12,0.24),uDusk);
      vec3 lin=amb+sunc*dif;
      vec4 col=vec4(mix(vec3(1.0,0.93,0.88),vec3(0.30,0.22,0.32),den),den);
      col.rgb*=lin;
      col.rgb=mix(col.rgb,bg,1.0-exp(-0.0011*t*t));
      col.w*=0.42;
      col.rgb*=col.w;
      sum+=col*(1.0-sum.w);
    }
    t+=max(0.06,0.045*t);
  }
  return clamp(sum,0.0,1.0);
}
void main(){
  vec2 p=(2.0*gl_FragCoord.xy-uRes)/uRes.y;
  float camY=mix(1.75,0.75,uDepth);
  vec3 ro=vec3(0.0,camY,0.0);
  vec3 ta=ro+vec3(0.0,mix(-0.16,-0.10,uDepth),1.0);
  vec3 ww=normalize(ta-ro);
  vec3 uu=normalize(cross(vec3(0.0,1.0,0.0),ww));
  vec3 vv=cross(ww,uu);
  vec3 rd=normalize(p.x*uu+p.y*vv+1.6*ww);
  vec3 bg=skyCol(rd,1.0);
  vec3 fogc=skyCol(normalize(vec3(rd.x,0.02,rd.z)),0.0);
  float j=fract(sin(dot(gl_FragCoord.xy,vec2(12.9898,78.233)))*43758.5453);
  vec4 res=raymarch(ro,rd,fogc,j);
  vec3 col=bg*(1.0-res.w)+res.xyz;
  // sun glare over clouds
  float s=clamp(dot(rd,sunDir()),0.0,1.0);
  col+=vec3(1.0,0.55,0.3)*0.18*pow(s,4.0)*(1.0-uDusk*0.7);
  // grade
  col=smoothstep(0.0,1.0,col)*0.35+col*0.65;
  col=pow(col,vec3(0.95,0.98,1.02));
  float v=length((gl_FragCoord.xy/uRes)-0.5);
  col*=1.0-0.35*v*v;
  gl_FragColor=vec4(col,1.0);
}`;

type Uniforms = Record<"uRes" | "uTime" | "uDepth" | "uDusk" | "uNoise", WebGLUniformLocation | null>;

export interface SkyOptions {
  scale?: number;
  time?: number;
  dusk?: number;
  speed?: number;
  preserve?: boolean;
}

function makeNoiseTex(gl: WebGLRenderingContext): WebGLTexture | null {
  const N = 256, data = new Uint8Array(N * N * 4);
  let seed = 1337;
  const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
  const R = new Uint8Array(N * N);
  for (let i = 0; i < N * N; i++) R[i] = Math.floor(rnd() * 256);
  for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) {
    const i = y * N + x;
    data[i * 4] = R[i];
    data[i * 4 + 1] = R[((y - 239) & 255) * N + ((x - 37) & 255)];
    data[i * 4 + 2] = 0; data[i * 4 + 3] = 255;
  }
  const tex = gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D, tex);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, N, N, 0, gl.RGBA, gl.UNSIGNED_BYTE, data);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.REPEAT);
  return tex;
}

export class Sky {
  canvas: HTMLCanvasElement;
  scale: number;
  minScale = 0.25;
  dusk: number;
  depth = 0;
  time: number;
  running = false;
  speed: number;
  failed = false;
  private gl: WebGLRenderingContext | null = null;
  private u = {} as Uniforms;
  private ro: ResizeObserver | null = null;
  private last = 0;
  private samples: number[] = [];

  constructor(canvas: HTMLCanvasElement, opts: SkyOptions = {}) {
    this.canvas = canvas;
    this.scale = opts.scale || 0.5;
    this.dusk = opts.dusk || 0;
    this.time = opts.time || 8;
    this.speed = opts.speed == null ? 1 : opts.speed;
    const gl = canvas.getContext("webgl", { antialias: false, alpha: false, powerPreference: "high-performance", preserveDrawingBuffer: !!opts.preserve });
    if (!gl) { this.failed = true; return; }
    this.gl = gl;
    const sh = (type: number, src: string) => {
      const s = gl.createShader(type)!;
      gl.shaderSource(s, src); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) { console.error(gl.getShaderInfoLog(s)); this.failed = true; }
      return s;
    };
    const pr = gl.createProgram()!;
    gl.attachShader(pr, sh(gl.VERTEX_SHADER, VERT));
    gl.attachShader(pr, sh(gl.FRAGMENT_SHADER, FRAG));
    gl.linkProgram(pr);
    if (!gl.getProgramParameter(pr, gl.LINK_STATUS)) { this.failed = true; return; }
    gl.useProgram(pr);
    const buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    const loc = gl.getAttribLocation(pr, "p");
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    (["uRes", "uTime", "uDepth", "uDusk", "uNoise"] as const).forEach((n) => (this.u[n] = gl.getUniformLocation(pr, n)));
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, makeNoiseTex(gl));
    gl.uniform1i(this.u.uNoise, 0);
    // The observer reports the canvas size as part of the normal layout pass (it fires once on observe), so the
    // sky never forces a synchronous layout of the whole page while it is being built (Lighthouse: forced reflow).
    this.ro = new ResizeObserver(([entry]) => {
      this.cssSize = { w: entry.contentRect.width, h: entry.contentRect.height };
      this.resize();
    });
    this.ro.observe(canvas);
  }

  private cssSize: { w: number; h: number } | null = null;

  resize(): void {
    if (this.failed || !this.gl || !this.cssSize) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = Math.max(2, Math.round(this.cssSize.w * dpr * this.scale));
    const h = Math.max(2, Math.round(this.cssSize.h * dpr * this.scale));
    if (this.canvas.width !== w || this.canvas.height !== h) {
      this.canvas.width = w; this.canvas.height = h;
    }
    this.gl.viewport(0, 0, w, h);
    if (!this.running) this.draw();
  }

  draw(): void {
    if (this.failed || !this.gl) return;
    const gl = this.gl;
    gl.uniform2f(this.u.uRes, this.canvas.width, this.canvas.height);
    gl.uniform1f(this.u.uTime, this.time);
    gl.uniform1f(this.u.uDepth, this.depth);
    gl.uniform1f(this.u.uDusk, this.dusk);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }

  private frame = (now: number): void => {
    if (!this.running) return;
    const dt = this.last ? Math.min(0.05, (now - this.last) / 1000) : 0.016;
    this.last = now;
    this.time += dt * this.speed;
    this.draw();
    // adaptive resolution: track gaps between frames
    this.samples.push(dt);
    if (this.samples.length >= 30) {
      const avg = this.samples.reduce((a, b) => a + b, 0) / this.samples.length;
      this.samples = [];
      if (avg > 0.028 && this.scale > this.minScale) { this.scale = Math.max(this.minScale, this.scale * 0.82); this.resize(); }
    }
    requestAnimationFrame(this.frame);
  };

  start(): void { if (this.failed || this.running) return; this.running = true; this.last = 0; requestAnimationFrame(this.frame); }
  stop(): void { this.running = false; }

  /** Stops the loop and drops the resize observer (route unmount). The GL context is released only once the
   *  canvas has left the page: a canvas hands back the same context on the next getContext(), so losing it while
   *  the canvas stays mounted (React StrictMode re-runs effects in development) would break the next Sky on it. */
  destroy(): void {
    this.stop();
    this.ro?.disconnect();
    this.ro = null;
    const gl = this.gl, canvas = this.canvas;
    this.gl = null;
    this.failed = true;
    setTimeout(() => { if (!canvas.isConnected) gl?.getExtension("WEBGL_lose_context")?.loseContext(); }, 0);
  }
}
