import { track } from "./analytics.js";
const API = "https://api.example.com/v2/data";
function init() { console.log("init-v2"); }
function bonus() { return 42; }
document.addEventListener("DOMContentLoaded", init);
fetch(API).then((r) => r.json());
