"use strict";

// Browser scene drawn from the SAQI world and positions reported by the controller.
const orchardColors = ["#608f55", "#82a54f", "#58966f", "#8c9f58"];

function stationProjection(width, height, mode, robotX, angle, tilt, zoom) {
  const groundPlan = mode === "plan", local = mode === "camera";
  const originX = local ? robotX : 5.75;
  const originY = local ? .85 : 2;
  const scale = local ? Math.min(width / 5.4, height / 4)
    : zoom * Math.min(width / 16, height / 12);
  const bearing = groundPlan || local ? 0 : angle;
  const elevation = groundPlan ? Math.PI / 2 : local ? .42 : tilt;
  const right = Math.cos(bearing), forward = Math.sin(bearing);
  const rise = Math.sin(elevation), look = Math.cos(elevation);
  return ([x, y, z]) => {
    const u = right * (x-originX) + forward * (y-originY);
    const v = right * (y-originY) - forward * (x-originX);
    const depth = v * look + z * rise;
    const perspective = local ? 5 / Math.max(2, 5 + depth) : 1;
    return [width / 2 + u * scale * perspective,
      height * (local ? .72 : .53) + (v * rise - z * look) * scale * perspective, depth];
  };
}

function drawCanal(ctx, width, height, model, mode, selected, angle, tilt, zoom) {
  const overhead = mode === "plan", camera = mode === "camera";
  const robot = model.r;
  const project = stationProjection(width, height, mode, robot.x, angle, tilt, zoom);
  const ground = [], objects = [];
  const boxFaces = [[0,1,5,4],[1,2,6,5],[2,3,7,6],[3,0,4,7],[4,5,6,7]];

  function face(batch, vertices, paint, outline) {
    const points = vertices.map(project);
    const depth = points.reduce((sum, point) => sum + point[2], 0) / points.length;
    batch.push({points, depth, paint, outline});
  }
  function plane(batch, x1, y1, x2, y2, z, paint, outline) {
    face(batch, [[x1,y1,z],[x2,y1,z],[x2,y2,z],[x1,y2,z]],paint,outline);
  }
  function box(x,y,z,w,d,h,top,wall="#637a74") {
    if (overhead) {
      plane(objects,x,y,x+w,y+d,z+h,top);
      return;
    }
    const corners = [[x,y,z],[x+w,y,z],[x+w,y+d,z],[x,y+d,z],
      [x,y,z+h],[x+w,y,z+h],[x+w,y+d,z+h],[x,y+d,z+h]];
    for (const [index, indices] of boxFaces.entries()) {
      face(objects,indices.map(i => corners[i]),index === 4 ? top : wall,"#172e2b99");
    }
  }
  function paintFaces(batch) {
    for (const {points, paint, outline} of batch) {
      ctx.beginPath();
      ctx.moveTo(points[0][0],points[0][1]);
      for (const [x,y] of points.slice(1)) ctx.lineTo(x,y);
      ctx.closePath();
      ctx.fillStyle = paint;
      ctx.fill();
      if (outline) {
        ctx.strokeStyle = outline;
        ctx.lineWidth = 1;
        ctx.stroke();
      }
    }
  }
  function label(point, lines, fill) {
    const [x,y] = project(point);
    const size = width < 360 ? 11 : 13, spacing = size+3;
    ctx.font = `600 ${size}px "Segoe UI", sans-serif`;
    ctx.textBaseline = "middle";
    ctx.textAlign = "center";
    ctx.direction = "ltr";
    const w = Math.max(...lines.map(line => ctx.measureText(line).width)) + 14, h = lines.length*spacing+5;
    ctx.beginPath();
    ctx.roundRect(x-w/2,y-h/2,w,h,5);
    ctx.fillStyle = fill;
    ctx.fill();
    ctx.fillStyle = "#142924";
    lines.forEach((line,index) => ctx.fillText(line,x,y+(index-(lines.length-1)/2)*spacing));
    return [x,y];
  }

  ctx.save();
  ctx.fillStyle = "#102526";
  ctx.fillRect(0,0,width,height);
  if (!camera) {
    ctx.fillStyle = "#294748";
    for (let x=12; x<width; x+=24) for (let y=12; y<height; y+=24) ctx.fillRect(x,y,1,1);
  }

  plane(ground,-2.3,-3.15,13.8,8.07,-.18,"#6a7055","#87937a");
  plane(ground,.55,-2.84,12.16,-.02,0,"#28515b","#60797a");
  if (model.vol > 0) {
    const waterZ = .015 + .19 * Math.min(1,model.vol/model.c.reservoir.capacityL);
    plane(ground,.61,-2.72,12.12,-.1,waterZ,"#277f92");
    if (model.c.reservoir.inletLps > .045 || model.g.some(gate => gate.flow > .045)) {
      for (let i=0; i<11; i++) {
        const x = .8 + ((i*1.04+model.t*.87)%11), y = -2.5 + (i%4)*.59;
        plane(ground,x,y,Math.min(x+.35,12),y+.028,waterZ+.012,"#7acadb");
      }
    }
  }
  box(.55,-2.96,0,11.65,.13,.48,"#aab8ac");
  box(12.16,-2.96,0,.15,3,.48,"#aab8ac");
  box(-.58,-.63,-.04,1.15,1.04,.32,"#405954","#293f3d");
  if (robot.count) box(-.37,-.38,.27,.57,.45,.18,"#a4824a","#71603c");
  for (const x of [-1.92,-.89]) {
    box(x,-2.8,.68,.86,1.22,.07,"#567b8d","#263f50");
    for (let j=0; j<4; j++) box(x+.08,-2.73+j*.27,.75,.7,.2,.01,"#254e70");
  }

  for (const [index,gate] of model.g.entries()) {
    const x = model.c.robot.stationsM[index];
    const focus = selected === index && !camera;
    plane(ground,x-1.37,1.6,x+1.37,7.65,-.09,focus?"#696e46":"#505e42",focus?"#dfc176":"#7f8d65");
    plane(ground,x-.62,.34,x+.62,5.55,.006,"#314746");
    if (gate.flow > .045) {
      plane(ground,x-.54,.39,x+.54,5.49,.022,"#238ba8");
      for (let i=0; i<7; i++) {
        const y = .44 + ((i*.72 + model.t*(1+gate.flow*.075))%4.8);
        plane(ground,x-.38,y,x+.4,y+.04,.03,"#76d6dd");
      }
    }
    for (const side of [-1,1]) {
      box(x+side*.64-.064,.33,0,.13,5.22,.22,"#abb4a1");
      box(x+side*.66-.06,.45,0,.12,.2,1.37,"#bac7b4");
      for (const y of [3.43,4.56,5.69,6.82]) {
        const tree = x+side*1.02, peak = [tree,y,1.02];
        const ring = [[tree-.32,y,.42],[tree,y-.38,.42],[tree+.32,y,.42],[tree,y+.38,.42]];
        box(tree-.055,y-.08,-.05,.11,.16,.48,"#866449","#634b3a");
        ring.forEach((point,i) => face(objects,[point,ring[(i+1)%4],peak],
          i < 2 ? orchardColors[index%4] : "#4f794b"));
      }
    }
    const opening = gate.ap*.0065;
    box(x-.54,.465,.08+opening,1.08,.17,.64,gate.blocked?"#d99b55":"#8fada6",gate.blocked?"#9e663d":"#55716f");
    if (gate.dirt > 18) {
      box(x-.34,-.17,.08,.28,.23,gate.dirt*.006,"#be9b57","#885c36");
      box(x+.06,-.31,.09,.36,.21,gate.dirt*.004,"#a9894c","#705539");
    }
  }

  for (const y of [-.48,.29]) {
    box(-.64,y-.06,2.1,12.8,.12,.12,"#b0cac1","#66847d");
    for (const x of [-.6,3.52,6.52,9.52,12.08]) box(x-.075,y-.075,0,.15,.15,2.1,"#9bad9d");
  }
  const rake = 1.44-robot.z;
  box(robot.x-.36,-.57,2.22,.72,1.02,.27,"#f9ca68","#aa7337");
  if (!overhead) {
    box(robot.x-.065,-.27,rake,.13,.13,2.29-rake,"#a8bcc0","#596d74");
    box(robot.x-.46,-.34,rake,.92,.26,.13,"#eaba5d","#a87243");
    for (let i=-3; i<=3; i++) box(robot.x+i*.13-.026,-.31,rake-.16,.052,.13,.2,"#aabbb7","#6e8887");
  }

  paintFaces(ground);
  paintFaces(objects.sort((a,b) => a.depth-b.depth));
  if (camera) {
    ctx.restore();
    return [];
  }
  if (Number.isFinite(robot.target) && Math.abs(robot.x-robot.target) > .04) {
    const [x1,y1] = project([robot.x,.77,2.25]), [x2,y2] = project([robot.target,.77,2.25]);
    ctx.setLineDash([5,5]);
    ctx.lineWidth = 2;
    ctx.strokeStyle = "#ffd185";
    ctx.beginPath();
    ctx.moveTo(x1,y1);
    ctx.lineTo(x2,y2);
    ctx.stroke();
    ctx.setLineDash([]);
  }
  label([robot.x,-.36,2.65],["R1"],"#f5ca75");
  const targets = model.g.map((gate,index) => {
    const x = model.c.robot.stationsM[index];
    const color = gate.blocked ? "#e9a561" : gate.flow > .045 ? "#8cdeec"
      : index === selected ? "#d2e98e" : "#c8d9cf";
    const moisture = gate.soilFault ? "—" : Math.round(gate.wet)+"%";
    const lines = [width < 340 ? gate.id : gate.id+"  "+moisture];
    if (overhead && width >= 425) lines.push(gate.flow.toFixed(1)+" L/s");
    return label([x,2.15,overhead?0:.72],lines,color);
  });
  ctx.restore();
  return targets;
}
