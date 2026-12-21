// Independent editions never send questions, identifiers or reader state to a service.
const explorer=node("div","","explore"), options=node("div","","choices"), response=node("div","","reply");
const nav=node("div","","nav"), actions=node("div","","browse");
const styles=node("style",[
 ".nav,.choices,.browse{display:flex;flex-wrap:wrap;gap:8px;align-items:center}",
 ".explore{margin-bottom:18px;border-bottom:1px solid var(--line);padding-bottom:14px}",
 ".nav button,.choices button,.browse button{font-size:14px;text-align:left;padding:5px 10px}",
 ".browse input{flex:1}.browse{margin-top:12px}.choices{margin-top:10px}",
 ".nav [aria-pressed=true],.choices [aria-pressed=true]{background:var(--sea);color:white}",
 ".nav span{font-size:13px;color:var(--muted);margin-left:auto}",
 ".reply{padding-top:8px;font-size:14px;color:var(--sea)}.reply button{margin:6px 6px 0 0;font-size:13px}",
 ".route{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin:7px 0}.route span{color:var(--muted);font-size:13px}",
 ".route button{font-size:13px;line-height:1.5;text-align:left;padding:5px 9px}",
 ".route b{font-size:13px;width:70px;font-weight:500;color:var(--sea)}",
 "@media(max-width:700px){.browse input{min-width:60%}.nav span{display:none}.nav button,.choices button{font-size:13px}}"
].join("\n"));
document.head.append(styles);
$("#bar").after(explorer);
explorer.append(nav,actions,options,response);
const byId=new Map(lib.entries.map(e=>[e.id,e]));
const methods=[...new Set(lib.relations.map(r=>r.concept))].sort((a,b)=>a.localeCompare(b,"zh"));
const keyFor=s=>s.normalize("NFKC").toLowerCase().trim().replace(/\s+/g," ").replace(/[?。]+$/u,"").trim();
const known=new Map(lib.questions.map(x=>[keyFor(x.question),x.entry]));
const examples=lib.questions.filter((x,i)=>lib.questions.findIndex(y=>y.entry===x.entry)===i);
const modes=["查阅","知识问答","方法关联"];
let view=0;
function goTo(entry){
 q.value=kind.value=topic.value="";current=entry;paired=false;
 refresh();
 results.querySelector("[aria-current=true]")?.scrollIntoView({block:"nearest"});
 if(innerWidth<=800)reader.scrollIntoView();
}
function openConcept(label){
 switchMode(2);
 const select=actions.querySelector("select");
 select.value=label;
 select.onchange();
 explorer.scrollIntoView({block:"start"});
}
function addConcepts(box,e){
 const edges=lib.relations.filter(r=>r.entry===e.id);
 if(edges.length){
   box.append(node("h3","方法与概念"));
   for(const r of edges){
     const line=node("div","","route");
     line.append(node("b",r.predicate),node("span","→"),button(r.concept,()=>openConcept(r.concept)));
     box.append(line);
   }
 }
 const citations=new Set(e.citations.map(c=>c.work));
 const others=lib.entries.filter(x=>x!==e&&x.citations.some(c=>citations.has(c.work)));
 if(others.length){
   box.append(node("h3","引用相同文献的条目"));
   for(const x of others){
     const line=node("div","","route");
     line.append(button(x.id+"　"+x.title,()=>goTo(x)));
     box.append(line);
   }
 }
}
function suggest(value){
 const ignored=new Set(["什么","怎么","如何","的是","是否","可以","哪些","为何","the","what","how","is"]);
 const words=[...new Set([...(value.match(/[a-z][a-z0-9-]+/g)||[]),...Array.from(value.matchAll(/(?=([\u3400-\u9fff]{2}))/g),m=>m[1])])].filter(t=>!ignored.has(t));
 return lib.entries.map(e=>{
   const head=[e.title,...lib.relations.filter(r=>r.entry===e.id).map(r=>r.concept),...e.topics].join(" ").toLowerCase();
   const body=e.body.toLowerCase();
   return [words.reduce((s,t)=>s+(head.includes(t)?3:body.includes(t)?1:0),0),e];
 }).filter(v=>v[0]>0).sort((a,b)=>b[0]-a[0]).slice(0,5).map(v=>v[1]);
}
function switchMode(next){
 view=next;
 Array.from(nav.querySelectorAll("button")).forEach((b,i)=>b.setAttribute("aria-pressed",String(i===view)));
 actions.replaceChildren();options.replaceChildren();response.replaceChildren();
 if(view===1){
   const field=node("input","");field.placeholder="输入问题，或选择下方已整理的问题";field.maxLength=512;
   field.setAttribute("aria-label","向本版提问");
   function ask(value){
     field.value=value;
     const key=keyFor(value),target=known.get(key);
     response.replaceChildren();
     if(!key){response.textContent="请输入问题。";return}
     if(target){
       response.textContent="已收录回答 · "+target+"　文献出处随答案列出";
       goTo(byId.get(target));return;
     }
     const leads=suggest(key);
     response.append(node("div",leads.length?"本版未收录这个问题的答案。以下条目仅供进一步查阅。":"本版未收录答案，也没有匹配的阅读线索。"));
     for(const e of leads)response.append(button(e.id+"　"+e.title,()=>goTo(e)));
     reader.replaceChildren(node("article","本次未找到已整理的回答。可选择其他问题或查阅左侧条目。"));
     reader.classList.remove("two");
   }
   actions.append(field,button("提问",()=>ask(field.value)));
   field.onkeydown=ev=>{if(ev.key==="Enter"&&!ev.isComposing)ask(field.value)};
   const suggestion=x=>button(x.question,()=>ask(x.question));
   for(const x of examples.slice(0,3))options.append(suggestion(x));
   if(examples.length>3)options.append(button("全部问题（"+examples.length+"）",()=>{
     options.replaceChildren(...examples.map(suggestion));
   }));
   response.setAttribute("aria-live","polite");
   response.textContent="按已整理的问题回答。未收录时只给阅读线索，本次提问留在浏览器内。";
   field.focus();
 }else if(view===2){
   const list=node("select","");list.setAttribute("aria-label","选择方法或概念");
   list.style.maxWidth="100%";
   for(const m of methods)list.add(new Option(m,m));
   list.onchange=()=>{
     options.replaceChildren();response.replaceChildren();
     const edges=lib.relations.filter(r=>r.concept===list.value);
     response.append(node("div","按文献导读中的作用分组，点击文献可查出处。"));
     for(const pred of new Set(edges.map(r=>r.predicate))){
       const line=node("div","","route");line.append(node("b",pred),node("span","→"));
       for(const r of edges.filter(r=>r.predicate===pred)){
         const e=byId.get(r.entry), w=works.get(e.citations[0].work);
         const b=button(e.id+" · "+w.authors[0]+" ("+w.year+")",()=>goTo(e));b.title=e.title;
         line.append(b);
       }
       response.append(line);
     }
   };
   actions.append(list);
   const most=[...methods].sort((a,b)=>lib.relations.filter(r=>r.concept===b).length-lib.relations.filter(r=>r.concept===a).length).slice(0,5);
   for(const m of most)actions.append(button(m,()=>{list.value=m;list.onchange()}));
   if(most.length){list.value=most[0];list.onchange()}
 }
 refresh();
}
modes.forEach((name,i)=>nav.append(button(name,()=>switchMode(i))));
nav.append(node("span",examples.length+" 个问题　·　"+methods.length+" 个概念　·　"+lib.relations.length+" 条关系"));
$("#reset").addEventListener("click",()=>switchMode(0));
switchMode(0);
