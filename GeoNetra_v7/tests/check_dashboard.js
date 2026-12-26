// Execute the real client against a recorded simulation snapshot without a flight link.
const fs=require('fs'),vm=require('vm'),assert=require('assert');
let html=fs.readFileSync(__dirname+'/../groundstation/dashboard.html','utf8');
const script=html.split('<script>')[1].split('</script>')[0];
let nodes={};
for(let [,id] of html.matchAll(/id="([^"]+)"/g))nodes[id]={children:[],replaceChildren(){},removeAttribute(){},getContext:()=>new Proxy({},{get:()=>()=>{}})};
let env={atob,Date,document:{getElementById:id=>nodes[id]},location:{},setInterval(){},WebSocket:class{}};
vm.createContext(env);vm.runInContext(script,env);
env.draw(JSON.parse(fs.readFileSync(__dirname+'/sample.json')));
assert.equal(nodes.requested.textContent,'AUTO');assert(nodes.gas.textContent.includes('TRACKING'));
console.log('PASS: simulated dashboard render logic');
