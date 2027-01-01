'use strict';
const $ = selector => document.querySelector(selector);
const all = selector => [...document.querySelectorAll(selector)];
const preview = $('#preview'), movie = $('#movie'), replay = $('#replay');
const reduce = matchMedia('(prefers-reduced-motion: reduce)');
let zh = false, current = 0, concept = 0, split = 0;
const tr = values => values[zh ? 1 : 0];
const examples = [
  ['655', ['When to turn left','何时左转'], 'RouteSkills',
    ['Leave the bedroom. Turn left into the hallway opposite the bookshelf. Go to the end of the hallway. Go left to the white couch.',
     '离开卧室，左转进入书架对面的走廊。走到走廊尽头，再向左走到白色沙发旁。'],
    ['The first opening comes too soon. TopoActNav follows the hallway to its end before turning toward the white couch.',
     '第一个路口还没到走廊尽头。智能体继续前进，随后左转走向白色沙发。']],
  ['516', ['A blocked approach','受阻后改道'], 'Movement Validation',
    ['Walk past the sink, and through the open door. Make a hard left at the closed brown and frosted glass french doors, and then a hard right.. Walk past the kitchen, and wait near the sofa end table.',
     '经过水池，穿过打开的门。在关闭的棕色磨砂玻璃双开门处向左急转，然后向右急转。经过厨房，在沙发边桌附近等待。'],
    ['Three forward actions each move just 1.5 cm. With 1.41 m left to the waypoint, the controller reports a blockage and the agent chooses a new approach.',
     '连续三次前进，每次仅移动 1.5 厘米。距离航点还剩 1.41 米时，控制器报告受阻，智能体重新选路。']],
  ['568', ['Looking back to stop','回看历史视角'], 'Visual memory',
    ['Exit the room and then go down the hallway until you get a frame on the wall to your right with a bear and balloons that says "welcome" and wait there.',
     '离开房间，沿走廊前行，直到右侧墙上出现画着小熊和气球、写有“welcome”的相框，在那里等待。'],
    ['At node 12 the agent inspects a stored view from node 8 before stopping. The camera shows the physical route. The inspection itself involves no movement.',
     '智能体在节点 12 调取节点 8 的历史图像，然后停止。视频呈现实际移动过程，回看图像时智能体停留在原处。']],
  ['232', ['Climbing the stairs','单目上楼'], 'Single-view RGB-D',
    ['Exit the bathroom, go up the stairs, turn right, walk down the hall, enter the room at the end of the hall, wait at the sculpture.',
     '离开浴室，上楼，右转沿走廊走，进入尽头的房间，在雕塑旁等待。'],
    ['A single camera sweeps the room before moving. On the stairs, horizontal progress and a steady change in height help the controller interpret a short approach.',
     '单摄像头先原地环视。上楼时，控制器结合水平进展和连续的高度变化，判断是否已经到达预测航点。']]
];
$('#affiliations').onclick=()=>$('#institutions').showModal();
const concepts = [
  ['overview', ['Global topological action space','全局拓扑动作空间'], ['A frontier is an unexplored waypoint linked to a place the agent has visited. The model can inspect the stored view and select that frontier even after it leaves the camera’s field of view. Here, move(g7) selects a destination four segments away.','前沿节点是从某个已访问位置发现、尚未到达的航点。即使它已离开当前视野，模型仍可回看当时的图像并选择它。图中的 move(g7) 一次就选中了四段路径之外的目的地。']],
  ['architecture', ['Hierarchical execution','分层执行'], ['The planner routes the agent through visited nodes 1, 2 and 3 to reach g7. The controller executes the route without calling the model at intermediate nodes. In the Base run of episode 439, one such decision triggered 19 forward steps and 17 turns.','规划器经过已访问的节点 1、2、3 前往 g7，控制器在中间节点无需再次调用模型。第 439 条 Base 实验记录了类似的过程，一次决策触发了 19 次前进和 17 次转向。'], ['nonlocal','439']],
  ['routeskills', ['RouteSkills','RouteSkills 指令跟踪'], ['We distilled 18 skills from expert trajectories and instructions. At each decision, the current clause activates up to two skills. For “go through the doorway, then turn left,” the agent checks that it has crossed the threshold before it turns.','我们从专家轨迹和指令中提炼出 18 项技能。每次决策依据当前指令进度激活至多两项。比如执行“穿过门，再左转”时，智能体需要先从画面确认自己已越过门槛。'], ['hallway','655']],
  ['movement', ['Movement Validation','Movement Validation 移动校验'], ['After each segment, the controller compares the measured position with the target. If the agent stops short or gets blocked, execution pauses. The graph records the actual endpoint so the model can plan a different approach.','每段路径结束后，控制器将实测位置与目标位置比较。若只走完一部分或遇到阻挡，控制器中止当前路线，按实际落点更新拓扑图，让模型重新选择路径。'], ['blocked','516']],
  ['elevation', ['Single-view RGB-D','单视角 RGB-D'], ['After an initial sweep, the agent gets one forward RGB-D frame per move. It can turn in place to gather and align additional views. On stairs, the controller uses elevation change to decide when horizontal distance can confirm arrival.','开局环视后，智能体每次移动只接收一帧前向 RGB-D 观测。它可以原地转向，对齐同一位置的多个视角来预测航点。上楼时，控制器根据高度变化判断能否用水平距离确认到达。']]
];

// The video and both projections share one time base, including in-place turns.
function trace(selector, data) {
  const svg = $(selector), {size, path, marks, times} = data;
  const isHero = selector === '#heroRoute';
  svg.setAttribute('viewBox', '0 0 ' + size.join(' '));
  const coords = path.map(p => p.join(',')).join(' ');
  const stops = marks.map(i => path[i].join(',')).filter((p,i,a) => a.indexOf(p) === i);
  svg.innerHTML = '<polyline points="'+coords+'" stroke="#fff" stroke-width="15"/>'+
    '<polyline points="'+coords+'" stroke="#fc5526" stroke-width="9"/>'+
    stops.map((p,i) => '<circle cx="'+p.split(',')[0]+'" cy="'+p.split(',')[1]+'" r="'+
      (i === 0 || i === stops.length-1 ? 17 : 10)+'" fill="#fff" stroke="#f45124" stroke-width="7"/>').join('')+
    '<g><circle r="34" fill="#ff511a" opacity=".26"/><circle r="19" stroke="#fff" stroke-width="6" fill="#f45124"/><circle r="6" fill="white"/></g>';
  const pointer = svg.querySelector('g');
  function move(seconds) {
    const frame = seconds * 24;
    let n = times.findIndex(t => t > frame);
    if (n < 0) n = times.length-1;
    const t = Math.min(1,(frame-times[n-1]) / (times[n]-times[n-1]));
    const [x,y] = path[n-1].map((v,k) => v+(path[n][k]-v)*t);
    pointer.setAttribute('transform','translate('+x+' '+y+') scale('+(isHero ? 1 : .86)+')');
  }
  move(0);
  return move;
}
function sync(video) {
  let raf;
  const draw = () => {
    if (video.move) video.move(video.currentTime);
    if (!video.paused && !video.ended) raf = requestAnimationFrame(draw);
  };
  for (const type of ['playing','seeked','pause','ended']) video.addEventListener(type, () => {
    cancelAnimationFrame(raf);
    draw();
  });
}
preview.move = trace('#heroRoute', routes.hero);
sync(preview);
sync(movie);
let autoplay = !reduce.matches, inView = false;
function follow() {
  if (autoplay && inView && !replay.open && !document.hidden) preview.play().catch(()=>{});
  else preview.pause();
}
new IntersectionObserver(entries => {inView = entries[0].isIntersecting;follow()}).observe($('.scene'));
document.addEventListener('visibilitychange',follow);
function playbackLabel() {
  $('#toggle use').setAttribute('href',preview.paused ? '#play' : '#pause');
  $('#toggle').ariaLabel = preview.paused ? tr(['Play','播放']) : tr(['Pause','暂停']);
}
preview.onplay = preview.onpause = playbackLabel;
$('#toggle').onclick = () => {autoplay=preview.paused;follow()};
function updateDetails() {
  const [id,title,method,instruction,finding] = examples[current];
  $('#replayName').textContent = tr(title);
  $('#episode').textContent = 'EP. '+id+'  /  '+method;
  $('#instruction').textContent = '“'+tr(instruction)+'”';
  $('#finding').textContent = tr(finding);
  $('#readout').innerHTML = '<span>'+tr(['Path','路径'])+' '+ routes[id].length.toFixed(2)+' m</span><span>NE '+routes[id].ne.toFixed(2)+' m</span>';
}
function addStops({marks, path, size, times}) {
  const plan = $('.plan');
  plan.querySelectorAll('button').forEach(b => b.remove());
  // Turning in place can create several decisions at the same position.
  const seen = new Set();
  for (const index of marks) {
    const [x,y] = path[index];
    if (seen.has(x+','+y)) continue;
    seen.add(x+','+y);
    const button = document.createElement('button');
    const seconds = times[index]/24;
    button.style.left = x/size[0]*100+'%';
    button.style.top = y/size[1]*100+'%';
    button.title = tr(['Jump to ','跳至 '])+seconds.toFixed(1)+' s';
    button.setAttribute('aria-label', button.title);
    button.onclick = () => { movie.currentTime = seconds };
    plan.append(button);
  }
}
function openVideo(index, start = 0) {
  current = index;
  const id = examples[index][0];
  updateDetails();
  $('.plan img').src = 'media/'+id+'-map.webp';
  movie.move = trace('#progressMap', routes[id]);
  addStops(routes[id]);
  movie.classList.toggle("single",id==="232");
  movie.poster = 'media/'+id+'.jpg';
  movie.src = 'media/'+id+'.mp4';
  if (start) movie.currentTime = start;
  if (!replay.open) replay.showModal();
  follow();
  movie.play().catch(()=>{});
}
replay.onclose = () => {movie.pause();movie.removeAttribute('src');movie.load();follow()};
$('#next').onclick = () => openVideo((current+1)%examples.length);
$('#watch').onclick = () => openVideo(0);
$('#enlarge').onclick = () => openVideo(0,preview.currentTime);
all('dialog').forEach(d => {
  d.querySelector('[data-close]').onclick = () => d.close();
  d.onclick = e => {if(e.target!==d) return;
    const r=d.getBoundingClientRect();
    if(e.clientX<r.left || e.clientX>r.right || e.clientY<r.top || e.clientY>r.bottom) d.close()};
});
function gallery() {
  $('#gallery').innerHTML = examples.map(([id,title],i) => {
    const seconds = Math.round(routes[id].times.at(-1)/24);
    return '<button class="reel" data-index="'+i+'"><div class="poster"><img src="media/'+id+'.jpg" alt=""><svg><use href="#play"/></svg><time>0:'+String(seconds).padStart(2,'0')+'</time></div><div class="mono">EP. '+id+' &nbsp;/&nbsp; '+(i===3?tr(['Single view','单视角']):tr(['Panorama','全景']))+'</div><h3>'+tr(title)+'</h3></button>';
  }).join('');
  all('.reel').forEach((b,i) => b.onclick=()=>openVideo(i));
}
function method() {
  $('#concepts').innerHTML=concepts.map(([,title,body],i) =>
    '<button aria-expanded="'+(concept===i)+'" class="'+(i===concept?'selected':'')+'">'+tr(title)+'</button>'+
    (i===concept?'<p>'+tr(body)+'</p>':'')).join('');
  all('#concepts > button').forEach((b,i)=>b.onclick=()=>{
    concept=i;method();all('#concepts > button')[i].focus({preventScroll:true});
  });
  const example=concepts[concept][3];
  if(example){
    const button=document.createElement('button');
    button.className='case-link';
    button.textContent=tr(['View episode '+example[1]+' diagram ↗','查看第 '+example[1]+' 条轨迹图 ↗']);
    button.onclick=()=>openFigure('../assets/'+example[0]+'.png?v=topoactnav',button.textContent);
    $('#concepts p').append(button);
  }
  $('#plate img').src='../assets/'+concepts[concept][0]+'.png?v=topoactnav';
  $('#plate img').alt=tr(concepts[concept][1]);
}
$('#plate').onclick=()=>openFigure($('#plate img').src,$('#plate img').alt);
function openFigure(src,alt){
  const d=$('#figure');
  d.classList.remove('zoom');
  $('#figure img').src=src;
  $('#figure img').alt=alt;
  d.showModal();
}
$('#figure img').onclick=()=>$('#figure').classList.toggle('zoom');

// Order and precision follow docs/results.csv.
const results = [["R2R-CE", "Native100", "Base", "100", "74", "100", "3.20", "79.00", "74.00", "63.60", "73.69"],
  ["R2R-CE", "Native100", "Base + RouteSkills", "100", "76", "100", "2.92", "81.00", "76.00", "65.38", "76.07"],
  ["R2R-CE", "Native100", "Base + MV", "100", "75", "100", "2.63", "82.00", "75.00", "64.38", "75.47"],
  ["R2R-CE", "Native100", "TopoActNav", "100", "78", "100", "2.56", "81.00", "78.00", "68.36", "77.96"],
  ["R2R-CE", "Native100", "Single A · Base", "100", "60", "100", "3.92", "68.00", "60.00", "52.18", "68.41"],
  ["R2R-CE", "Native100", "Single B · Base + Elevation-aware MV", "100", "64", "100", "3.67", "71.00", "64.00", "55.52", "66.14"],
  ["R2R-CE", "Native100", "Single C · Base + Aligned WP", "100", "64", "100", "3.75", "70.00", "64.00", "53.91", "66.02"],
  ["R2R-CE", "Native100", "Single D · TopoActNav", "100", "65", "100", "3.92", "73.00", "65.00", "56.18", "66.39"],
  ["R2R-CE", "val_unseen", "Base", "1839", "1262", "1839", "3.48", "75.58", "68.62", "56.66", "69.73"],
  ["R2R-CE", "val_unseen", "TopoActNav", "1839", "1283", "1839", "3.32", "75.37", "69.77", "58.77", "71.54"],
  ["RxR-CE", "val_unseen (en-US)", "TopoActNav", "1223", "822", "1223", "4.32", "68.77", "67.21", "53.09", "70.18"],
  ["HM3D-v2", "val", "TopoActNav", "1000", "839", "1000", "1.22", "86.90", "83.90", "43.50", ""],
  ["HM3D-OVON", "val_unseen", "TopoActNav", "3000", "1964", "3000", "2.52", "68.67", "65.47", "46.17", ""]];
const views = [
  [['R2R · Full','R2R · 全量'],[8,9],['R2R-CE val_unseen, panoramic input. TopoActNav succeeds on 1,283 of 1,839 routes. Of the matched routes, 185 switch to success and 164 switch to failure.','R2R-CE 验证集未见场景，全景输入。TopoActNav 成功完成 1,839 条中的 1,283 条。逐条对比，185 条由失败转为成功，164 条由成功转为失败。']],
  [['R2R · Native100','R2R · 全景 100'],[0,1,2,3],['All four configurations use the same 100 native start poses across 10 scenes. This subset informed configuration selection and is included in the full split.','四组配置采用 10 个场景中相同的 100 个原始起始位姿。这批样本参与了配置选择，也是全量验证集的一部分。']],
  [['Single view','单视角'],[4,5,6,7],['All four runs use RouteSkills on R2R-CE Native100. Base uses single-frame waypoint prediction (WP) and 3D movement validation (MV). TopoActNav combines aligned WP with elevation-aware MV.','四组均在 R2R-CE Native100 上使用 RouteSkills。Base 采用单帧航点预测（WP）和三维移动校验（MV）。TopoActNav 同时使用同位置多帧对齐的航点预测和感知高度变化的移动校验。']],
  [['RxR · English','RxR · 英语'],[10],['TopoActNav completed 822 of 1,223 routes successfully across 11 scenes. This split covers all US English guide instructions in RxR-CE val_unseen.','RxR-CE 未见场景验证集的全部美式英语引导指令，共 11 个场景、1,223 条任务，TopoActNav 成功完成 822 条。']],
  [['HM3D-v2','HM3D-v2'],[11],['Object-goal navigation across 36 validation scenes. Success requires an explicit stop less than one meter from a valid viewpoint.','目标物体导航，覆盖 36 个验证场景。成功要求智能体在距离有效观察点不足 1 米处主动停止。']],
  [['HM3D-OVON','HM3D-OVON'],[12],['Open-vocabulary object navigation across 36 unseen scenes and 49 target categories. TopoActNav succeeded in 1,964 of 3,000 episodes on the full val_unseen split.','开放词汇目标物体导航，覆盖 36 个未见场景和 49 个目标类别。TopoActNav 在 val_unseen 全部 3,000 条任务中成功完成 1,964 条。']]
];
const highlights = [
  [9, ['Panorama','全景']],
  [10, ['English','英语']],
  [11, ['ObjectNav','物体导航']],
  [12, ['ObjectNav','物体导航']]
];
function metrics() {
  $('#scores').innerHTML = highlights.map(([i,mode])=>{
    const row = results[i], count = Number(row[3]).toLocaleString('en-US');
    return '<div><span class="mono">'+row[0]+' / '+tr(mode)+'</span><strong>'+row[8]+'%</strong><small>'+tr(['Success rate','成功率'])+'<span>'+count+tr([' episodes',' 条任务'])+'</span>'+'</small></div>';
  }).join('');
  $('#splits').innerHTML=views.map(([title],i)=>'<button aria-pressed="'+(i===split)+'" class="'+(i===split?'selected':'')+'">'+tr(title)+'</button>').join('');
  all('#splits button').forEach((b,i)=>b.onclick=()=>{
    split=i;metrics();all('#splits button')[i].focus({preventScroll:true});
  });
  const headings=all('#results th').map(th=>th.textContent);
  const rows=views[split][1].map(i=>results[i]);
  const best=headings.slice(2).map((heading,k)=>{
    const values=rows.map(row=>parseFloat(row[6+k])).filter(Number.isFinite);
    return heading.endsWith('↓') ? Math.min(...values) : Math.max(...values);
  });
  $('#results tbody').innerHTML=rows.map(row=>{
    const label=row[2].replace(/^Single ([A-D]) · /, '<span class="preset">$1</span>');
    const cells=row.slice(6).map((value,k)=>{
      const isBest=parseFloat(value)===best[k];
      return '<td data-label="'+headings[k+2]+'">'+(isBest?'<strong>'+value+'</strong>':value||'—')+'</td>';
    });
    return '<tr><td>'+label+'</td><td data-label="'+headings[1]+'">'+Number(row[3]).toLocaleString('en-US')+'</td>'+cells.join('')+'</tr>';
  }).join('');
  $('#scope').textContent=tr(views[split][2]);
}
all('[data-zh]').forEach(el=>el.dataset.en=el.textContent);
function render() {
  document.documentElement.lang=zh?'zh-CN':'en';
  all('[data-zh]').forEach(el=>el.textContent=zh?el.dataset.zh:el.dataset.en);
  gallery();method();metrics();playbackLabel();
}
$('#language').onclick=()=>{zh=!zh;render()};
function menu(open) {
  $('nav').classList.toggle('open',open);
  $('#menu').setAttribute('aria-expanded',open);
}
$('#menu').onclick=()=>menu(!$('nav').classList.contains('open'));
$('header').addEventListener('click',e=>{if(e.target.closest('a'))menu(false)});
document.addEventListener('keydown',e=>{if(e.key==='Escape')menu(false)});
function highlight() {
  const sections=all('main>section');
  const active=scrollY+innerHeight>=document.documentElement.scrollHeight-3 ? sections.at(-1) :
    sections.filter(s=>s.getBoundingClientRect().top<=innerHeight*.35).at(-1);
  for(const a of all('nav a'))a.classList.toggle('active',active && a.hash==='#'+active.id);
}
addEventListener('scroll',highlight,{passive:true});
$('#copyBib').onclick=async()=>{
  const el=$('code');
  let copied=false;
  try {await navigator.clipboard.writeText(el.textContent);copied=true}
  catch {
    const range=document.createRange();range.selectNodeContents(el);
    getSelection().removeAllRanges();getSelection().addRange(range);
    copied=document.execCommand('copy');
    if(copied)getSelection().removeAllRanges();
  }
  const label=$('#copyBib span');
  label.textContent=copied?tr(['Copied','已复制']):tr(['Select & copy','请手动复制']);
  setTimeout(()=>label.textContent=tr([label.dataset.en,label.dataset.zh]),2000);
};
render();
highlight();
