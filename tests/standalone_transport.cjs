"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const html = fs.readFileSync(
  path.join(__dirname, "../basthon/turtle/standalone.html"), "utf8"
);
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];

class Element {
  constructor() {
    this.style = {};
    this.attributes = {};
    this.children = [];
  }
  setAttribute(name, value) { this.attributes[name] = value; }
  addEventListener() {}
  appendChild(child) { this.children.push(child); }
  replaceChildren(...children) { this.children = children; }
}

const elements = Object.fromEntries(
  ["screen", "drawing", "writing", "turtles"].map(id => [id, new Element()])
);
const sockets = [];
const timers = [];
const frames = [];

class Socket {
  static OPEN = 1;
  constructor() {
    this.sent = [];
    this.readyState = Socket.OPEN;
    sockets.push(this);
  }
  send(message) { this.sent.push(JSON.parse(message)); }
  open() { this.onopen(); }
  receive(sequence, command) {
    this.onmessage({data: JSON.stringify({type: "command", sequence, command})});
  }
  close() {
    this.readyState = 3;
    this.onclose();
  }
}

vm.runInNewContext(script, {
  document: {
    getElementById: id => elements[id],
    createElementNS: () => new Element()
  },
  window: {
    location: {search: "", host: "127.0.0.1:1234", origin: "http://127.0.0.1:1234"},
    addEventListener() {},
    setTimeout: (callback, delay) => timers.push({callback, delay})
  },
  URLSearchParams,
  WebSocket: Socket,
  performance: {now: () => 0},
  requestAnimationFrame: callback => frames.push(callback)
});

async function testTransport() {
  // Failed connections keep retrying, with a bounded delay.
  for (let attempt = 0; attempt < 25; attempt++) {
    sockets.at(-1).close();
    const timer = timers.shift();
    assert.ok(timer.delay <= 10000);
    timer.callback();
  }

  let socket = sockets.at(-1);
  socket.open();
  assert.deepEqual(socket.sent, [{type: "resume", sequence: 0}]);
  socket.receive(1, {type: "background", color: "red"});
  socket.receive(2, {
    type: "move", turtle: "one", from: [0, 0], to: [10, 0],
    drawing: true, color: "black", width: 1, duration: 100
  });
  await new Promise(setImmediate);
  assert.equal(frames.length, 1);

  // A queued animation survives reconnect and is not added twice.
  socket.close();
  timers.shift().callback();
  socket = sockets.at(-1);
  socket.open();
  assert.deepEqual(socket.sent, [{type: "resume", sequence: 2}]);
  socket.receive(2, {type: "move"});
  socket.receive(3, {type: "background", color: "blue"});
  frames.shift()(100);
  await new Promise(setImmediate);
  assert.equal(elements.drawing.children.length, 1);
  assert.equal(elements.screen.style.backgroundColor, "blue");

  // A gap triggers reconnect from the last contiguous command.
  socket.receive(5, {type: "background", color: "green"});
  assert.equal(socket.readyState, 3);
  timers.shift().callback();
  socket = sockets.at(-1);
  socket.open();
  assert.deepEqual(socket.sent, [{type: "resume", sequence: 3}]);
}

testTransport().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
