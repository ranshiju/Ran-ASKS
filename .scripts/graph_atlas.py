"""Source-domain atlas of traceable directed triples and their undirected projection."""
from collections import defaultdict
from math import sqrt
from pathlib import PurePosixPath

PALETTE = ('#68d6bf', '#91c6fc', '#d0b1f3', '#70c6d4', '#b3d49c', '#e5b79c')
BACKGROUND = '#102b3d'
GOLD = '#ffcc70'


def read_atlas(conn, args, resolve_source):
    domain = args.atlas
    prefix = domain + '/raw/'
    domain_names = {'academic', 'admin', 'teaching', 'business', 'private', 'cross-domain'}

    def in_scope(locator):
        return locator and locator.startswith(prefix) and '..' not in PurePosixPath(locator.split('#')[0]).parts

    evidence = defaultdict(set)
    titles = {}
    columns = {r[1] for r in conn.execute('PRAGMA table_info(edge_evidence)')}
    join = 'LEFT JOIN edge_evidence v ON e.id=v.edge_id' if columns else ''
    if 'superseded_by' in columns:
        join += " AND (v.superseded_by IS NULL OR v.superseded_by='')"
    extra = 'v.source' if columns else 'NULL'
    excluded = set()
    query = f"""
        SELECT e.subject, e.predicate, e.object, e.source, a.title, b.title, {extra}
        FROM edges e LEFT JOIN nodes a ON e.subject=a.path LEFT JOIN nodes b ON e.object=b.path
        {join}
        WHERE e.confidence='可追溯' AND e.source GLOB ?
        ORDER BY e.subject, e.predicate, e.object, e.id
    """
    for subject, predicate, obj, primary, a, b, secondary in conn.execute(query, (prefix+'*',)):
        if not in_scope(primary):
            continue
        if any(n.partition('/')[0] in domain_names - {domain} for n in (subject, obj)):
            excluded.add((subject, predicate, obj))
            continue
        sources = evidence[subject, predicate, obj]
        sources.add(primary)
        if in_scope(secondary):
            sources.add(secondary)
        titles.update(((subject, a or subject), (obj, b or obj)))
    if not evidence:
        raise ValueError('No traceable relationships with primary Raw sources in '+domain)
    if args.node and args.node not in titles:
        raise ValueError('Focus node missing in selected domain: '+args.node)
    nodes = [{'id':key, 'title':titles[key]} for key in sorted(titles)]
    index = {node['id']:i for i, node in enumerate(nodes)}
    locators = sorted(set().union(*evidence.values()))
    source_indices = {loc:i for i,loc in enumerate(locators)}
    edges = [{'subject':index[s], 'predicate':p, 'object':index[o],
              'sources':[source_indices[loc] for loc in sorted(sources)]}
             for (s,p,o),sources in evidence.items()]
    pairs = sorted({tuple(sorted((e['subject'],e['object']))) for e in edges})
    source_links = [resolve_source(loc) for loc in locators]
    return {'schema':'graph-atlas-v1', 'scope':args.graph, 'selection':{
        'domain':domain, 'primary_source_prefix':prefix, 'confidence':'可追溯',
        'outside_domain_triples':len(excluded),
        'source_locators':len(source_links), 'unresolved_locators':sum(s['href'] is None for s in source_links),
        'nodes':len(nodes), 'directed_triples':len(edges), 'undirected_pairs':len(pairs),
        'raw_files':len({loc.partition('#')[0] for loc in locators}), 'focus':args.node},
        'nodes':nodes, 'edges':edges, 'pairs':pairs, 'sources':source_links,
        'palette':PALETTE}


def layout(data):
    """Place communities in proportional regions, with a spring layout inside each region."""
    import networkx as nx

    graph = nx.Graph()
    graph.add_nodes_from(range(len(data['nodes'])))
    graph.add_edges_from(data['pairs'])
    groups = sorted(nx.community.louvain_communities(graph, seed=42), key=lambda g:(-len(g), min(g)))

    def place(groups_in_region, x, y, width, height):
        if len(groups_in_region) == 1:
            group_id, members = groups_in_region[0]
            coordinates = nx.spring_layout(graph.subgraph(sorted(members)), seed=42, iterations=55)
            for dim in range(2):
                values = [pt[dim] for pt in coordinates.values()]
                low, high = min(values), max(values)
                for i, pt in coordinates.items():
                    fraction = (pt[dim]-low)/(high-low) if high > low else .5
                    data['nodes'][i]['xy'[dim]] = round((x,y)[dim] + (.06+.88*fraction)*(width,height)[dim], 3)
            for i in members:
                data['nodes'][i].update(group=group_id, radius=round(1.7+min(4,sqrt(graph.degree(i))*.42), 2))
            return
        area = sum(len(members) for _, members in groups_in_region)
        cuts = []
        used = 0
        for split, (_, members) in enumerate(groups_in_region[:-1], 1):
            used += len(members)
            cuts.append((abs(2*used-area), split, used/area))
        _, split, part = min(cuts)
        if width >= height:
            place(groups_in_region[:split], x, y, width*part, height)
            place(groups_in_region[split:], x+width*part, y, width*(1-part), height)
        else:
            place(groups_in_region[:split], x, y, width, height*part)
            place(groups_in_region[split:], x, y+height*part, width, height*(1-part))
    place(list(enumerate(groups)), 15, 15, 1170, 670)


def render_png(data, output, dpi):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.collections import LineCollection
    from matplotlib.colors import to_rgba
    from matplotlib.figure import Figure
    from matplotlib.patches import Circle

    fig = Figure(figsize=(12,7), dpi=dpi, facecolor=BACKGROUND)
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0,0,1,1), xlim=(0,1200), ylim=(700,0))
    ax.set_axis_off()
    nodes = data['nodes']
    focus = data['selection']['focus']
    segments, colors, widths = [], [], []
    for a,b in data['pairs']:
        s,t = nodes[a],nodes[b]
        selected = focus in (s['id'],t['id'])
        color = GOLD if selected else PALETTE[s['group'] % len(PALETTE)]
        alpha = 1 if selected else (.38 if s['group']==t['group'] else .13)
        width = 1.2 if selected else .4
        if a == b:
            ax.add_patch(Circle((s['x'], s['y']-5), 5, fill=False, edgecolor=color, alpha=alpha, lw=width))
        else:
            segments.append([(s['x'], s['y']), (t['x'], t['y'])])
            colors.append(to_rgba(color,alpha))
            widths.append(width)
    ax.add_collection(LineCollection(segments,colors=colors,linewidths=widths))
    for selected in (False, True):
        batch = [n for n in nodes if (n['id']==focus) == selected]
        ax.scatter([n['x'] for n in batch],[n['y'] for n in batch],
                   s=[65 if selected else n['radius']**2 for n in batch],
                   c=[GOLD if selected else PALETTE[n['group'] % len(PALETTE)] for n in batch],
                   linewidths=0, zorder=3+selected)
    fig.savefig(output)


HTML = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>ASKS · 知识关系图谱</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#faf9f4;color:#142f3d;font:16px/1.5 "Source Sans 3",system-ui,sans-serif}
header{padding:18px 3vw;border-bottom:1px solid #c6d0cc}h1{font-size:clamp(22px,3vw,36px);margin:0}
main{display:grid;grid-template-columns:minmax(0,2.2fr) minmax(260px,1fr);gap:22px;padding:22px 3vw}
figure{margin:0}svg{width:100%;background:#102b3d;display:block;touch-action:none;cursor:crosshair}
figcaption,small{color:#49616c;font-size:.86em}figcaption{margin-top:.55em}
aside{min-width:0}input,button{font:inherit}input{width:100%;padding:.5em}button{color:#164d63;cursor:pointer;background:transparent;border:0;text-align:left}
.hit{display:block;border-bottom:1px solid #dde3dd;width:100%;padding:.35em 0}h2{font-size:1.2em;overflow-wrap:anywhere}
#detail{max-height:58vh;overflow:auto}article{border-top:1px solid #c8d1ce;padding:.6em 0;overflow-wrap:anywhere}
a{color:#156075}article small{display:block}#hits{max-height:12em;overflow:auto}
@media(max-width:760px){main{grid-template-columns:1fr}#detail{max-height:none}}
</style><header><h1>ASKS · 知识关系图谱</h1><div id="summary"></div></header>
<main><figure><svg viewBox="0 0 1200 700" id="map" role="img" aria-label="知识关系全图"></svg>
<figcaption>颜色表示按连接划分的社群。同一对节点的多条关系共用一条线。点击节点查看原文，滚轮缩放，拖动平移。 <button id="reset">复位</button></figcaption></figure>
<aside><label>查找论文或概念<input id="search" type="search" placeholder="输入标题或关键词"></label>
<div id="hits"></div><h2 id="title">选择节点查看关系</h2><div id="detail"></div></aside></main>
<script>
const data = __DATA__;
const {nodes, edges, pairs, sources, selection, palette} = data;
const byId = id => document.getElementById(id);
const map = byId('map');
const domainLabels = {academic:'学术',admin:'行政',teaching:'教学',business:'业务',private:'私有'};
byId('summary').textContent = domainLabels[selection.domain]+'库 · '+selection.nodes.toLocaleString()+' 个节点 · '
    +selection.directed_triples.toLocaleString()+' 条可溯源关系 · '+selection.undirected_pairs.toLocaleString()+' 对相连节点';
function shape(tag, attrs, parent) {
    const el = document.createElementNS('http://www.w3.org/2000/svg',tag);
    for (const [key,value] of Object.entries(attrs)) el.setAttribute(key,value);
    parent.append(el);
    return el;
}
function line(a,b,parent,attrs) {
    const n = nodes[a], m = nodes[b];
    if (a === b) return shape('circle',{cx:n.x,cy:n.y-5,r:5,fill:'none',...attrs},parent);
    return shape('line',{x1:n.x,y1:n.y,x2:m.x,y2:m.y,...attrs},parent);
}
function dot(i,parent,attrs) {
    const n = nodes[i];
    const el = shape('circle',{cx:n.x,cy:n.y,r:n.radius,fill:palette[n.group%palette.length],...attrs},parent);
    el.dataset.node = i;
    shape('title',{},el).textContent = n.title;
}
const background = shape('g',{},map);
for (const [a,b] of pairs) {
    const n = nodes[a], m = nodes[b];
    line(a,b,background,{stroke:palette[n.group%palette.length],opacity:n.group===m.group ? .38 : .13});
}
nodes.forEach((_,i) => dot(i,background,{}));
const overlay = shape('g',{},map);
function selectNode(i) {
    const n = nodes[i];
    const related = edges.filter(e => e.subject===i || e.object===i);
    overlay.replaceChildren();
    background.setAttribute('opacity','.45');
    const neighbors = new Set(related.map(e => e.subject===i ? e.object : e.subject));
    for (const j of neighbors) line(i,j,overlay,{stroke:'#ffcc70','stroke-width':2});
    for (const j of neighbors) dot(j,overlay,{fill:'#ffcc70'});
    dot(i,overlay,{fill:'#ffcc70',stroke:'#fff',r:6});
    byId('title').textContent = n.title+' · '+related.length+' 条关系';
    const detail = byId('detail');
    detail.replaceChildren();
    for (const e of related) {
        const row = document.createElement('article');
        row.textContent = nodes[e.subject].title+' → '+e.predicate+' → '+nodes[e.object].title;
        for (const index of e.sources) {
            const s = sources[index], small = document.createElement('small');
            const label = document.createElement(s.href ? 'a' : 'span');
            label.textContent = s.href ? s.locator : s.locator+'（本地文件未定位）';
            if (s.href) { label.href=s.href; label.target='_blank'; label.rel='noopener'; }
            small.append(label); row.append(small);
        }
        detail.append(row);
    }
    detail.scrollTop = 0;
}
byId('search').oninput = event => {
    const q = event.target.value.trim().toLowerCase();
    const hits = byId('hits');
    hits.replaceChildren();
    if (!q) return;
    const matches = nodes.map((n,i)=>[n,i]).filter(([n])=>(n.title+' '+n.id).toLowerCase().includes(q));
    for (const [n,i] of matches.slice(0,30)) {
        const button = document.createElement('button');
        button.className='hit'; button.textContent=n.title;
        button.onclick=()=>{selectNode(i); hits.replaceChildren();};
        hits.append(button);
    }
    if (!matches.length) hits.textContent='没有匹配节点';
    if (matches.length>30) hits.append('显示前 30 项，可继续输入以缩小范围。');
};
let box = [0,0,1200,700], drag = null;
function update() { map.setAttribute('viewBox',box.join(' ')); }
function point(event) { return new DOMPoint(event.clientX,event.clientY).matrixTransform(map.getScreenCTM().inverse()); }
map.onwheel = event => {
    event.preventDefault();
    const p = point(event), factor = event.deltaY>0 ? 1.2 : 1/1.2;
    if (box[2]*factor<30 || box[2]*factor>2400) return;
    box = [p.x+(box[0]-p.x)*factor,p.y+(box[1]-p.y)*factor,box[2]*factor,box[3]*factor];
    update();
};
map.onpointerdown = event => {
    drag={x:event.clientX,y:event.clientY,node:event.target.dataset.node,box:[...box],scale:map.getScreenCTM().a};
    map.setPointerCapture(event.pointerId);
};
map.onpointermove = event => {
    if (!drag) return;
    box[0]=drag.box[0]-(event.clientX-drag.x)/drag.scale;
    box[1]=drag.box[1]-(event.clientY-drag.y)/drag.scale;
    update();
};
map.onpointercancel=()=>{drag=null;};
map.onpointerup = event => {
    if (drag && drag.node!==undefined && Math.hypot(event.clientX-drag.x,event.clientY-drag.y)<4) selectNode(+drag.node);
    drag=null;
};
byId('reset').onclick=()=>{
    box=[0,0,1200,700];update();overlay.replaceChildren();background.setAttribute('opacity','1');
    byId('search').value='';byId('hits').replaceChildren();byId('detail').replaceChildren();
    byId('title').textContent='选择节点查看关系';
};
if (selection.focus) selectNode(nodes.findIndex(n=>n.id===selection.focus));
</script></html>"""
