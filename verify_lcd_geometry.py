#!/usr/bin/env python3
"""Geometry assertions for lcd.html (7-segment).

Checks (on 4 viewports, frozen time):
- Symmetric margins and centered content in SVG/viewBox coordinates (center x = 189 for viewBox 378).
- Segment connectivity for digit '0' and '8' (all lit segments form one connected component per digit).
  Connectivity = nearest distance between segment polygons <= 2.5 SVG units (defined gap g=2, miter tolerance).

Exit 0 only when all assertions pass.
"""
import asyncio, json, sys
from pathlib import Path
from playwright.async_api import async_playwright

REPO = Path(__file__).resolve().parent
VIEWS = [(800, 300), (1074, 672), (1280, 720), (1920, 1080)]

JS = r"""
() => {
  const svg = document.getElementById('face');
  const vb = svg.viewBox.baseVal;
  const segs = [...svg.querySelectorAll('polygon.seg')];
  const digits = [];
  for (let d = 0; d < 6; d++) digits.push(segs.slice(d*7, d*7+7).map(s => s.getAttribute('points')));
  function parsePts(pts){
    return pts.trim().split(/\s+/).map(p => { const [x,y]=p.split(',').map(Number); return {x,y}; });
  }
  function bboxOfPts(arr){
    let minX=1e9,minY=1e9,maxX=-1e9,maxY=-1e9;
    for(const p of arr){ if(p.x<minX)minX=p.x; if(p.y<minY)minY=p.y; if(p.x>maxX)maxX=p.x; if(p.y>maxY)maxY=p.y; }
    return {minX,minY,maxX,maxY,cx:(minX+maxX)/2,cy:(minY+maxY)/2};
  }
  const allPts = segs.flatMap(s => parsePts(s.getAttribute('points')));
  const all = bboxOfPts(allPts);
  function distPointSeg(px,py,ax,ay,bx,by){
    const dx=bx-ax, dy=by-ay, len2=dx*dx+dy*dy;
    let t=len2?((px-ax)*dx+(py-ay)*dy)/len2:0; t=Math.max(0,Math.min(1,t));
    const qx=ax+t*dx, qy=ay+t*dy; return Math.hypot(px-qx, py-qy);
  }
  function minDistPoly(A,B){
    let m=1e9;
    for(let i=0;i<A.length;i++){ const a1=A[i], a2=A[(i+1)%A.length];
      for(let j=0;j<B.length;j++){ const b1=B[j], b2=B[(j+1)%B.length];
        m=Math.min(m, distPointSeg(a1.x,a1.y,b1.x,b1.y,b2.x,b2.y));
        m=Math.min(m, distPointSeg(b1.x,b1.y,a1.x,a1.y,a2.x,a2.y));
      }
    }
    return m;
  }
  function components(polys, threshold){
    const n=polys.length; const parent=[...Array(n).keys()];
    function find(x){ while(parent[x]!==x){ parent[x]=parent[parent[x]]; x=parent[x]; } return x; }
    function union(a,b){ a=find(a); b=find(b); if(a!==b) parent[b]=a; }
    const edges=[];
    for(let i=0;i<n;i++) for(let j=i+1;j<n;j++){ const d=minDistPoly(polys[i],polys[j]); if(d<=threshold) union(i,j); edges.push({i,j,d:+d.toFixed(3)}); }
    const comps={}; for(let i=0;i<n;i++){ const r=find(i); comps[r]=(comps[r]||0)+1; }
    return {components:Object.keys(comps).length, edges};
  }
  const d0 = [0,1,2,3,4,5].map(i=>parsePts(digits[0][i]));
  const d8 = [0,1,2,3,4,5,6].map(i=>parsePts(digits[0][i]));
  return {
    viewBox: {x:vb.x,y:vb.y,w:vb.width,h:vb.height},
    allBBox: all,
    digit0: components(d0, 2.5),
    digit8: components(d8, 2.5),
  };
}
"""

async def main():
    failures = []
    details = []
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        for vp in VIEWS:
            context = await browser.new_context(viewport={'width':vp[0],'height':vp[1]})
            page = await context.new_page()
            await page.goto((REPO / 'lcd.html').as_uri() + '?src=local&freeze=1')
            await page.wait_for_timeout(800)
            r = await page.evaluate(JS)
            vb = r['viewBox']; bb = r['allBBox']
            left_margin = bb['minX'] - vb['x']
            right_margin = (vb['x'] + vb['w']) - bb['maxX']
            center = bb['cx']
            expected_center = vb['x'] + vb['w'] / 2
            center_ok = abs(center - expected_center) <= 1.0
            margins_ok = abs(left_margin - right_margin) <= 1.0
            conn0 = r['digit0']['components'] == 1
            conn8 = r['digit8']['components'] == 1
            case = {'viewport': f'{vp[0]}x{vp[1]}', 'center': center, 'expected_center': expected_center,
                    'left_margin': left_margin, 'right_margin': right_margin,
                    'digit0_components': r['digit0']['components'], 'digit8_components': r['digit8']['components'],
                    'digit0_max_gap': max(e['d'] for e in r['digit0']['edges']),
                    'digit8_max_gap': max(e['d'] for e in r['digit8']['edges'])}
            details.append(case)
            if not center_ok: failures.append(f"{case['viewport']}: center {center} != {expected_center}")
            if not margins_ok: failures.append(f"{case['viewport']}: margins L={left_margin} R={right_margin}")
            if not conn0: failures.append(f"{case['viewport']}: digit0 components={r['digit0']['components']}")
            if not conn8: failures.append(f"{case['viewport']}: digit8 components={r['digit8']['components']}")
            await context.close()
        await browser.close()
    result = {'status': 'passed' if not failures else 'failed', 'failures': failures, 'details': details}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not failures else 1

if __name__ == '__main__':
    sys.exit(asyncio.run(main()))
