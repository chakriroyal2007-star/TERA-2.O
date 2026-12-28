import { roadObjects, route, vehicles, type Drive, type RoadObject } from "./roadSimulator";

const W = 800;
const H = 440;
const horizon = 137;

export function paintRoad(ctx: CanvasRenderingContext2D, drive: Drive) {
  const stage = route[drive.stage];
  const wet = stage.kind === "puddle";
  const sky = ctx.createLinearGradient(0, 0, 0, horizon + 50);
  sky.addColorStop(0, wet ? "#43526e" : "#375a83");
  sky.addColorStop(1, wet ? "#a0aab2" : "#edc596");
  ctx.fillStyle = sky;
  ctx.fillRect(0, 0, W, H);

  function polygon(points: number[][], fill: string) {
    ctx.fillStyle = fill;
    ctx.beginPath();
    points.forEach(([x, y], index) => index === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y));
    ctx.closePath();
    ctx.fill();
  }

  const project = (x: number, depth: number, height = 0) => {
    const scale = 380 / Math.max(1.5, depth);
    return { x: W / 2 + (x - drive.x) * scale, y: horizon + (1.58 - height) * scale, scale };
  };

  const strip = (x1: number, x2: number, near: number, far: number, color: string) => {
    const points = [project(x1, near), project(x2, near), project(x2, far), project(x1, far)];
    polygon(points.map(({ x, y }) => [x, y]), color);
  };

  polygon([[0, 140], [90, 86], [183, 130], [272, 89], [420, 136], [569, 99], [680, 126], [800, 92], [800, 191], [0, 191]], "#536678");
  ctx.fillStyle = wet ? "#405253" : "#3d584d";
  ctx.fillRect(0, horizon, W, H - horizon);
  strip(-4.42, 4.42, 1.5, 135, wet ? "#596274" : "#777a7c");
  strip(-3.5, 3.5, 1.5, 135, wet ? "#3c4656" : "#383f49");
  strip(-3.48, -3.40, 1.5, 135, "#d9dad3");
  strip(3.40, 3.48, 1.5, 135, "#d9dad3");

  for (let marker = Math.ceil((drive.distance + 1.5) / 8) * 8; marker < drive.distance + 125; marker += 8) {
    strip(-0.043, 0.043, marker - drive.distance, marker - drive.distance + 3.2, "#e2dfd6");
  }

  const block = (x: number, depth: number, height: number, shade: string) => {
    const base = project(x, depth);
    const top = project(x, depth, height);
    const width = Math.min(400, base.scale * 2.25);
    ctx.fillStyle = shade;
    ctx.fillRect(top.x - width / 2, top.y, width, base.y - top.y);
    ctx.fillStyle = "#d6aa74";
    for (let floor = 0.8; floor < height - 0.2; floor += 0.85) {
      const window = project(x, depth, floor);
      ctx.fillRect(window.x - width * 0.26, window.y, width * 0.17, Math.max(0.7, base.scale * 0.26));
      ctx.fillRect(window.x + width * 0.09, window.y, width * 0.17, Math.max(0.7, base.scale * 0.26));
    }
  };

  const lamp = (x: number, depth: number) => {
    const base = project(x, depth);
    const top = project(x, depth, 3.6);
    ctx.fillStyle = "#465150";
    ctx.fillRect(base.x - Math.max(0.5, base.scale * 0.025), top.y, Math.max(1, base.scale * 0.05), base.y - top.y);
    ctx.fillStyle = "#ffe7ab";
    ctx.fillRect(top.x - base.scale * 0.23, top.y, base.scale * 0.46, Math.max(1, base.scale * 0.085));
  };

  for (let post = Math.floor((drive.distance + 125) / 16) * 16; post > drive.distance + 3; post -= 16) {
    const depth = post - drive.distance;
    block(-7.6, depth + 6, 2.7 + (post % 5) * 0.5, post % 3 ? "#526b6a" : "#6b646e");
    if (post % 3) block(8.4, depth + 5, 3.2, "#546475");
    lamp(4.8, depth);
    lamp(-4.8, depth + 6);
  }

  const signDepth = stage.at - drive.distance;
  if ((stage.kind === "crossing" || stage.kind === "finish") && signDepth > 1.5 && signDepth < 120) {
    if (stage.kind === "crossing") {
      strip(-3.45, 3.45, signDepth, signDepth + 0.45, "#f4f0db");
      for (let x = -3.3; x < 3.4; x += 0.74) strip(x, x + 0.42, signDepth + 2, signDepth + 4.9, "#f0e9d7");
    } else {
      strip(-3.4, 3.4, signDepth, signDepth + 19, "#45645a");
      strip(-3.4, 3.4, signDepth, signDepth + 0.4, "#d8e8a9");
    }
    const signal = project(4.2, signDepth, 3.15);
    const stand = project(4.2, signDepth);
    const size = Math.max(2, signal.scale * 0.23);
    ctx.fillStyle = "#252e39";
    ctx.fillRect(signal.x - size / 4, signal.y, size / 2, stand.y - signal.y);
    ctx.fillRect(signal.x - size, signal.y - size * 1.4, size * 2, size * 3.1);
    ctx.fillStyle = stage.kind === "finish" || drive.waiting >= 2.8 ? "#6df8a3" : "#ff6659";
    ctx.beginPath();
    ctx.arc(signal.x, signal.y, size * 0.68, 0, Math.PI * 2);
    ctx.fill();
  }

  function drawObject(object: RoadObject) {
    const depth = object.z - drive.distance;
    const ground = project(object.x, depth);
    const width = ground.scale * object.width;
    const x = ground.x - width / 2;
    if (object.kind === "puddle") {
      strip(object.x - 1.3, object.x + 1.3, Math.max(1.5, depth - 2), depth + 6, "#668598");
      strip(object.x - 0.9, object.x + 0.4, depth + 1, depth + 1.3, "#a9c6cf");
    } else if (object.kind === "cone") {
      const top = project(object.x, depth, 0.58);
      polygon([[x, ground.y], [ground.x + width / 2, ground.y], [top.x, top.y]], "#ef743f");
      ctx.fillStyle = "#f1e8d8";
      ctx.fillRect(ground.x - width * 0.18, (ground.y + top.y) / 2, width * 0.36, Math.max(1, ground.scale * 0.08));
    } else if (object.kind === "person") {
      const top = project(object.x, depth, 1.72);
      const size = Math.max(1.3, ground.scale * 0.16);
      ctx.fillStyle = "#f4c17d";
      ctx.beginPath();
      ctx.arc(top.x, top.y, size, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = "#7cd1c0";
      ctx.fillRect(top.x - size, top.y + size, size * 2, size * 3.5);
      ctx.fillStyle = "#202e38";
      const stride = Math.sin(drive.waiting * 15) * size * 0.7;
      ctx.fillRect(top.x - size + stride, top.y + size * 4.5, size * 0.77, size * 3.7);
      ctx.fillRect(top.x + size * 0.25 - stride, top.y + size * 4.5, size * 0.77, size * 3.7);
    } else {
      const height = object.kind === "van" ? 2.28 : object.kind === "door" ? 1.06 : 1.46;
      const top = project(object.x, depth, height).y;
      const lower = ground.y - (ground.y - top) * 0.2;
      ctx.fillStyle = "#252a31";
      ctx.fillRect(x - width * 0.027, lower, width * 1.054, ground.y - lower);
      ctx.fillStyle = object.color ?? "#da7862";
      ctx.fillRect(x, top, width, lower - top);
      ctx.fillStyle = "#203c51";
      ctx.fillRect(x + width * 0.12, top + (lower - top) * 0.1, width * 0.76, (lower - top) * 0.53);
      ctx.fillStyle = "#ff6a60";
      ctx.fillRect(x + width * 0.06, lower - width * 0.13, width * 0.18, width * 0.065);
      ctx.fillRect(x + width * 0.76, lower - width * 0.13, width * 0.18, width * 0.065);
      ctx.fillStyle = "#d9d2ae";
      ctx.fillRect(x + width * 0.39, lower - width * 0.11, width * 0.22, width * 0.05);
    }
  }

  roadObjects(drive).filter(({ z }) => z - drive.distance > 1.6 && z - drive.distance < 130)
    .sort((a, b) => b.z - a.z).forEach(drawObject);

  if (wet) {
    ctx.strokeStyle = "#d9e7f47d";
    ctx.lineWidth = 1;
    ctx.beginPath();
    for (let index = 0; index < 75; index++) {
      const x = ((index * 163 + drive.time * 54) % W + W) % W;
      const y = (index * 89 + drive.time * 310) % H;
      ctx.moveTo(x, y);
      ctx.lineTo(x - 6, y + 14);
    }
    ctx.stroke();
  }

  const hood = vehicles[drive.vehicle].color;
  if (drive.vehicle === "motorcycle") {
    polygon([[215, H], [283, 411], [348, 409], [373, 377], [427, 377], [452, 409], [517, 411], [585, H]], "#18242d");
    polygon([[345, H], [359, 391], [401, 384], [446, 393], [454, H]], hood);
  } else {
    polygon([[0, H], [63, 407], [198, 386], [600, 386], [733, 407], [800, H]], "#172934");
    polygon([[97, H], [164, 409], [232, 397], [568, 397], [636, 409], [703, H]], hood);
    polygon([[180, H], [242, 410], [561, 410], [621, H]], "#ffffff16");
  }
}
