'use strict';
class Timeline {
 constructor(){this.reset();}
 reset(){this.last={1:-1,2:-1};this.drops=0;}
 accept(kind,stamp,seq,now){if(seq<=this.last[kind]||now-stamp>850||stamp-now>100){this.drops++;return false;}this.last[kind]=seq;return true;}
 due(stamp,now){return Math.max(0,stamp+300-now);}
}
if(typeof module!=='undefined')module.exports=Timeline;
