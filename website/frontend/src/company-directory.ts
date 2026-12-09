// This is the next scheduled workflow window, not a guarantee of a live search.
export function nextWindow(schedule:string,now:Date){
 if(!schedule)return null;
 const hours=schedule==='indexed'?6:3;
 const slot=new Date(now);
 slot.setUTCMinutes(17,0,0);
 slot.setUTCHours(Math.floor(slot.getUTCHours()/hours)*hours);
 if(slot<=now)slot.setUTCHours(slot.getUTCHours()+hours);
 return slot.toISOString();
}
