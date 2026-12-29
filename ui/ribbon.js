// The satin "voice" ribbon from the Atticus launch film, drawn live. m winds it into a ball.
const V = `#version 300 es
in vec2 a;uniform float t,m,amp,off,asp,cz,ph,spin;out vec3 N,P;out vec2 uv;
vec3 wv(vec2 q){float u=q.x,v=q.y;float x=u*8.5;
 float e=amp*(.35+.65*abs(sin(u*2.1+t*.9+ph)));
 float y=off+e*(sin(x*.85-t*3.4+ph)*.75+sin(x*1.9+t*2.2+ph*2.)*.28);
 float z=sin(x*.6+t*1.3+ph)*1.1;
 float th=.55+1.15*sin(x*.42-t*1.1+ph*1.7)+.5*sin(x*.95+t*.8);
 float w=.62+.18*sin(x*.7+t+ph);
 return vec3(x,y+v*w*cos(th),z+v*w*sin(th));}
vec3 bl(vec2 q){float s=q.x*.5+.5;float la=(s-.5)*3.02;float lo=s*6.5*6.2832+spin;
 float l2=la+q.y*.2;return 1.55*vec3(cos(l2)*cos(lo),sin(l2),cos(l2)*sin(lo));}
vec3 f(vec2 q){float k=clamp(m*1.7-.7*abs(q.x),0.,1.);k=k*k*(3.-2.*k);return mix(wv(q),bl(q),k);}
void main(){vec3 p=f(a);float e=.004;vec3 dx=f(a+vec2(e,0))-p,dy=f(a+vec2(0,e*8.))-p;N=normalize(cross(dx,dy));P=p;uv=a;
 vec3 c=p-vec3(0,0,cz);float F=2.4;gl_Position=vec4(c.x*F/asp,c.y*F,(-c.z-.1)*1.0-1.,-c.z);}`;
const F = `#version 300 es
precision highp float;in vec3 N,P;in vec2 uv;uniform vec3 c0,c1,c2;uniform float cz;out vec4 o;
float sb(float x,float a,float b,float s){return smoothstep(a-s,a+s,x)*(1.-smoothstep(b-s,b+s,x));}
void main(){vec3 n=normalize(N),v=normalize(vec3(0,0,cz)-P);if(dot(n,v)<0.)n=-n;vec3 r=reflect(-v,n);
 float d=max(dot(n,normalize(vec3(-.4,.9,.6))),0.);float fr=pow(1.-max(dot(n,v),0.),3.);
 float env=sb(r.y,.35,.8,.16)*.85+sb(r.x,.45,.75,.1)*.5+sb(r.y,-.7,-.5,.1)*.25;
 vec3 b=mix(c0,c1,smoothstep(.05,.95,d));b=mix(b,c2,env*.75);b+=c2*fr*.35;
 b*=1.+.035*sin(uv.y*140.);o=vec4(b,1.);}`;
const rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255);

// Returns null without WebGL2; the page then simply has no ribbon.
export function ribbon(cv) {
  const g = cv.getContext('webgl2', { antialias: true, alpha: true });
  if (!g) return null;
  const p = g.createProgram();
  for (const [src, kind] of [[V, g.VERTEX_SHADER], [F, g.FRAGMENT_SHADER]]) {
    const s = g.createShader(kind); g.shaderSource(s, src); g.compileShader(s); g.attachShader(p, s);
  }
  g.bindAttribLocation(p, 0, 'a'); g.linkProgram(p);
  if (!g.getProgramParameter(p, g.LINK_STATUS)) return null;
  const NX = 900, NY = 14, vt = [], ix = [];
  for (let i = 0; i <= NX; i++) for (let j = 0; j <= NY; j++) vt.push(i / NX * 2 - 1, j / NY * 2 - 1);
  for (let i = 0; i < NX; i++) for (let j = 0; j < NY; j++) { const a = i * (NY + 1) + j, b = a + NY + 1; ix.push(a, b, a + 1, b, b + 1, a + 1); }
  g.bindBuffer(g.ARRAY_BUFFER, g.createBuffer()); g.bufferData(g.ARRAY_BUFFER, new Float32Array(vt), g.STATIC_DRAW);
  g.bindBuffer(g.ELEMENT_ARRAY_BUFFER, g.createBuffer()); g.bufferData(g.ELEMENT_ARRAY_BUFFER, new Uint32Array(ix), g.STATIC_DRAW);
  g.enableVertexAttribArray(0); g.vertexAttribPointer(0, 2, g.FLOAT, false, 0, 0);
  g.useProgram(p); g.enable(g.DEPTH_TEST);
  const at = {}, loc = k => at[k] ??= g.getUniformLocation(p, k);
  return strips => {
    const W = cv.clientWidth, H = cv.clientHeight, k = Math.min(devicePixelRatio, 2, Math.max(1, Math.sqrt(3e6 / (W * H || 1)))), w = Math.round(W * k), h = Math.round(H * k);   // 3 million pixels is sharp enough and stays smooth full screen
    if (!w || !h) return;
    if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
    g.viewport(0, 0, w, h); g.clearColor(0, 0, 0, 0); g.clear(g.COLOR_BUFFER_BIT | g.DEPTH_BUFFER_BIT);
    for (const { c, ...o } of strips) {
      for (const [n, v] of Object.entries({ m: 0, spin: 0, off: 0, ph: 0, cz: 9, ...o, asp: w / h })) g.uniform1f(loc(n), v);
      c.forEach((x, i) => g.uniform3fv(loc('c' + i), rgb(x)));
      g.drawElements(g.TRIANGLES, ix.length, g.UNSIGNED_INT, 0);
    }
  };
}
