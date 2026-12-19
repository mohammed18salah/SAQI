import {readFile,writeFile,mkdir} from "node:fs/promises";
import {join,resolve} from "node:path";
import {pathToFileURL,fileURLToPath} from "node:url";
import {createRequire} from "node:module";

const root=resolve(fileURLToPath(new URL("..",import.meta.url)));
const moduleRoot=process.env.SAQI_NODE_MODULES;
if(!moduleRoot) throw Error("Set SAQI_NODE_MODULES to the bundled Node package directory.");
const req=createRequire(join(moduleRoot,"..","saqi-build.cjs"));
const {Presentation,PresentationFile}=await import(pathToFileURL(req.resolve("@oai/artifact-tool")));
const base=join(root,"course");
const previews=join(root,"runs","course-slide-render");
await mkdir(previews,{recursive:true});
const data=JSON.parse(await readFile(join(base,"observations.json"),"utf8"));
const controls=data.checks.results, run=data.checks.runId;
const C={paper:"#F5F8F5",white:"#FFFFFF",ink:"#172828",green:"#123B37",muted:"#466261",border:"#CEDCD7",
  accent:"#1C8B7A",aqua:"#87DEC7",amber:"#A95923",dark:"#102824",soft:"#E0F1EA"};
const D=Presentation.create({slideSize:{width:1280,height:720}});
const font="Arial";
const pos=(left,top,width,height)=>({left,top,width,height});
function txt(s,value,x,y,w,h,opts={}) {
  const shape=s.shapes.add({geometry:"textbox",position:pos(x,y,w,h),fill:"none",
    line:{style:"solid",fill:"none",width:0}});
  shape.text=value;
  shape.text.style={fontFamily:font,fontSize:(opts.pt??22)+"pt",color:opts.color??C.ink,bold:opts.bold??false,
    alignment:opts.align??"left",verticalAlignment:"top",insets:{top:0,bottom:0,left:0,right:0}};
  return shape;
}
function rect(s,x,y,w,h,fill) {
  return s.shapes.add({geometry:"rect",position:pos(x,y,w,h),fill,
    line:{style:"solid",fill:"none",width:0}});
}
async function pic(s,file,x,y,w,h,alt,fit="contain") {
  s.images.add({blob:new Uint8Array(await readFile(join(base,file))),contentType:"image/png",
    alt,fit,position:pos(x,y,w,h)});
}
function slide(title,subtitle) {
  const s=D.slides.add();
  s.background.fill=C.paper;
  txt(s,title,66,47,1146,55,{pt:34,bold:true,color:C.green});
  txt(s,subtitle,68,112,1142,54,{pt:17,color:C.muted});
  return s;
}
function source(s,value) {txt(s,value,66,676,1148,29,{pt:10,color:C.muted});}
function group(s,x,y,w,heading,copy) {
  txt(s,heading,x,y,w,35,{pt:20,bold:true,color:C.green});
  txt(s,copy,x,y+42,w,80,{pt:17,color:C.muted});
}
const fmt=(x,n=2)=>Number(x).toFixed(n);
const ev=(file)=>"evidence/"+run+"/"+file;
const total=r=>Object.values(r.plots).reduce((sum,p)=>sum+p.deliveredL,0);
const delta=controls.estop[0].settledHold[0]-controls.estop[0].positionAtStop[0];

{
 const s=D.slides.add();s.background.fill=C.dark;
 await pic(s,ev("overview.png"),560,0,720,720,"Overview from the new Webots run","cover");
 txt(s,"SAQI",66,204,465,90,{pt:62,bold:true,color:C.aqua});
 txt(s,"Irrigation robot laboratory",70,308,440,110,{pt:36,bold:true,color:C.white});
 txt(s,"Webots R2025a\nIntegration results and lab exercises",72,450,446,78,{pt:20,color:"#C8E0D9"});
 txt(s,"Fixed overview camera, course verification run",72,660,450,38,{pt:10,color:"#C8E0D9"});
}
{
 const s=slide("Six prismatic axes share one canal","Four gates regulate water. One carriage and its rake service both sides of each interlock.");
 rect(s,88,314,1070,12,C.muted);
 const stations=[["Home","0 m"],["A","2 m"],["B","5 m"],["C","8 m"],["D","11 m"]];
 const xs=[110,272,509,746,983];
 stations.forEach(([a,b],i)=>{
   rect(s,xs[i],297,15,46,i===2?C.amber:C.accent);
   txt(s,a,xs[i]-15,252,100,35,{pt:20,bold:true,color:C.green});
   txt(s,b,xs[i]-15,358,100,30,{pt:16,color:C.muted});
 });
 txt(s,"+X",1110,264,90,35,{pt:18,color:C.green,bold:true});
 rect(s,516,389,5,97,C.amber);
 txt(s,"Z down, 0–1.18 m",541,436,355,44,{pt:18,color:C.amber,bold:true});
 group(s,84,526,530,"Gate sliders","Each branch has 0.65 m of commanded stroke and an independent position sensor.");
 group(s,660,526,535,"Carriage coordinates","X follows the rail at up to 1.6 m/s. Downward rake depth opposes world +Z.");
 source(s,"Geometry diagram from saqi.config.json and the ENU Webots world.");
}
{
 const s=slide("The controller remembers demand inside the band","At 48% moisture, plot A retained its previous state. Editing the live thresholds changed the decision.");
 await pic(s,"figures/hysteresis.png",62,171,775,436,"Recorded plot A moisture and measured gate travel");
 group(s,870,200,335,"Rising from dry","A kept its demand and the gate remained open.");
 group(s,870,335,335,"Falling from wet","A kept demand off at the same nominal reading.");
 group(s,870,470,335,"Edited while running","50% start and 70% stop reactivated A. Invalid edits left all prior values intact.");
 source(s,"Five recorded checkpoints. Shading shows the original 34–63% band.");
}
{
 const s=slide("Available flow follows eligible demand","With B and D wet, A and C shared the request pool in a 35:20 ratio before individual caps.");
 const a=controls.allocation;
 const bars=[["A dry",a.weighted.A.deliveredLps],["C with A dry",a.weighted.C.deliveredLps],["C after A closed",a.transferredC.deliveredLps]];
 bars.forEach(([label,value],i)=>{
   const y=210+i*98;
   txt(s,label,73,y+3,220,47,{pt:17,bold:true});
   rect(s,312,y,Math.round(value*67),37,i===2?C.amber:C.accent);
   txt(s,fmt(value)+" L/s",326+value*67,y+2,160,38,{pt:17,color:C.green,bold:true});
 });
 rect(s,72,521,1134,94,C.soft);
 txt(s,"Water balance",94,540,260,42,{pt:20,bold:true,color:C.green});
 txt(s,"Storage + irrigation + overflow = initial storage + inlet + signed adjustments",344,541,839,60,{pt:16,color:C.green});
 source(s,"Flow is modeled from measured aperture and hydraulic state. Max water residual "+data.checks.maxWaterResidualL.toExponential(2)+" L.");
}
{
 const s=slide("Cleaning requires measured gate closure","Approval and automatic dispatch use the same closure, alignment and low-flow checks.");
 await pic(s,ev("B-rake-webots.png"),76,174,520,334,"Webots carriage frame at B");
 await pic(s,ev("D-rake-webots.png"),682,174,520,334,"Webots carriage frame at D");
 txt(s,"B · X 5.000 m, depth 1.180 m in frame",82,513,520,42,{pt:16,bold:true,color:C.green});
 txt(s,"D · X 11.000 m, depth 1.132 m in frame",684,513,520,42,{pt:16,bold:true,color:C.green});
 txt(s,"Raise → travel → confirm closure and alignment → rake → return → unload → verify",83,583,1115,55,{pt:20,bold:true});
 source(s,"Two genuine mounted Webots camera frames. The independent automatic sequence verified B then D.");
}
{
 const s=slide("A fault latches before recovery can move the robot","Acknowledgement records receipt. Only a new, authorized action clears the path to recovery.");
 group(s,72,200,520,"Probe and actuator","The failed C probe closed its branch. A stalled A motor was detected after "+
    fmt(controls.actuator.stallDetectionS,3)+" s from a zero velocity cap in Webots.");
 group(s,654,200,536,"Screen monitoring","A persistent screen stayed isolated after acknowledgement. Verified readings cleared isolation after a supervised retry.");
 group(s,72,405,520,"Emergency stop","Measured travel overrun was "+fmt(delta,3)+" m before settling. A lowered rake stayed near its held position.");
 group(s,654,405,536,"Operator connection","Loss of the browser lease stopped the system. Reconnecting left the hold active until explicit resume.");
 source(s,"Deterministic run records and live Edge test. Stalled motor is a scripted actuator fault injection.");
}
{
 const s=slide("The battery ledger includes curtailment","At night the PV model produced 0 W. Recovery required the separate 13 Wh threshold.");
 const ps=controls.energy;
 const metrics=[["Night",fmt(ps.night.batteryWh,3)+" Wh","Reserve protection at 8 Wh"],
                ["Recharge",fmt(ps.solarRestart.batteryWh,3)+" Wh","Restart threshold crossed"],
                ["Full cell",fmt(ps.full.curtailedWh,4)+" Wh","Cumulative generated energy curtailed"]];
 metrics.forEach(([head,big,description],i)=>{
  const x=75+i*389;
  txt(s,head,x,228,350,50,{pt:22,bold:true,color:C.green});
  txt(s,big,x,303,360,65,{pt:39,bold:true,color:i===2?C.amber:C.accent});
  txt(s,description,x,407,347,57,{pt:17,color:C.muted});
 });
 rect(s,74,513,1130,101,C.soft);
 txt(s,"Stored = initial + generated + signed adjustments − served load − curtailment",95,540,1084,65,
     {pt:19,bold:true,color:C.green});
 source(s,"Educational energy model. Maximum absolute residual "+data.checks.maxEnergyResidualWh.toExponential(2)+" Wh.");
}
{
 const s=slide("Manual delivered more in these two conditions","Each 60 s pair used the same starting state, seed, disturbance and 4.000 s approval delay.");
 await pic(s,"figures/paired-delivery.png",64,182,731,385,"Paired volume totals by policy and start condition");
 const autoMixed=data.comparison.find(r=>r.condition==="mixed"&&r.policy==="automatic");
 const manualMixed=data.comparison.find(r=>r.condition==="mixed"&&r.policy==="manual");
 const autoLimited=data.comparison.find(r=>r.condition==="limited"&&r.policy==="automatic");
 const manualLimited=data.comparison.find(r=>r.condition==="limited"&&r.policy==="manual");
 group(s,817,184,383,"Mixed moisture",fmt(total(autoMixed))+" L automatic and "+fmt(total(manualMixed))+
       " L manual. Both screens verified around "+fmt(autoMixed.alarmToClearS)+" s from alarm.");
 group(s,817,339,383,"Limited source",fmt(total(autoLimited))+" L automatic and "+fmt(total(manualLimited))+
       " L manual. Both verification attempts stayed isolated at low head.");
 txt(s,"Read per-plot deficits, spill, energy and disposal times in paired-results.csv.",80,597,1110,43,{pt:18,bold:true,color:C.green});
 source(s,"Four Webots runs. Policy effects are descriptive for these fixtures and starting conditions.");
}
{
 const s=slide("Reproduce the lab from the offline bundle","Use a fresh run, record its ID and compare it with the archived native measurements.");
 group(s,76,205,518,"Run the station","Start-Webots.cmd opens the local dashboard. Use --lab checks for the scripted acceptance case.");
 group(s,654,205,528,"Keep the evidence","Record the run manifest, events, the fixed-step CSV and a camera frame with its sequence and time.");
 group(s,76,402,518,"Physical work still needed","Bench verification is needed for real flow, probe calibration, actuator braking and power consumption.");
 group(s,654,402,528,"Read the fixture","The Arabic lab guide and English report describe the scenarios, tolerances and compared policies.");
 txt(s,"Model 1.1.0  ·  Webots R2025a  ·  32 ms fixed step",76,590,1118,42,{pt:19,bold:true,color:C.green});
 source(s,"Course sources: Robotics Lab 08 and Fault Detection and Diagnosis in Robotic Systems.");
}
const file=await PresentationFile.exportPptx(D);
await file.save(join(base,"SAQI-Robotics-Lab.en.pptx"));
for(const [i,s] of D.slides.items.entries()) {
  const preview=await D.export({slide:s,format:"png",scale:1});
  await writeFile(join(previews,"slide-"+String(i+1).padStart(2,"0")+".png"),new Uint8Array(await preview.arrayBuffer()));
}
console.log("Exported "+D.slides.items.length+" slides and previews");

