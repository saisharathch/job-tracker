const $=id=>document.getElementById(id);
let leads=[];
function validUrl(raw){
 try{const u=new URL(raw);return ['https:','http:'].includes(u.protocol)&&!u.username&&!u.password?u.href:''}catch{return ''}
}
function render(){
 $('list').replaceChildren();
 for(const lead of leads){
  const item=document.createElement('article'),title=document.createElement('strong'),remove=document.createElement('button');
  title.textContent=lead.title;remove.textContent='Remove';remove.addEventListener('click',()=>void save(leads.filter(l=>l.url!==lead.url)));
  item.append(title,document.createElement('br'),remove);$('list').append(item);
 }
 $('export').disabled=!leads.length;$('output').value='';
}
async function save(next){
 try{await chrome.storage.local.set({leads:next});leads=next;render();$('message').textContent='Saved locally.'}catch{$('message').textContent='Storage unavailable.'}
}
$('form').addEventListener('submit',async e=>{
 e.preventDefault();const title=$('title').value.trim(),url=validUrl($('url').value.trim()),company=$('company').value.trim();
 if(!title||!url){$('message').textContent='Enter a title and valid HTTP(S) URL.';return}
 const next=[...leads.filter(l=>l.url!==url),{title,url,company}];
 if(next.length>100){$('message').textContent='Limit: 100 leads. Remove one first.';return}
 await save(next);
});
$('export').addEventListener('click',()=>{$('output').value=JSON.stringify(leads);$('output').select();$('message').textContent='Copy the selected JSON and import it into Job Tracker.'});
(async()=>{try{
 const stored=await chrome.storage.local.get('leads');leads=Array.isArray(stored.leads)?stored.leads.filter(l=>l&&typeof l.title==='string'&&typeof l.url==='string'&&validUrl(l.url)).slice(0,100):[];render();
 const [tab]=await chrome.tabs.query({active:true,currentWindow:true});$('title').value=(tab?.title||'').slice(0,200);$('url').value=(validUrl(tab?.url||'')).slice(0,2000);
}catch{$('message').textContent='Could not read the active tab; enter the job manually.'}})();
