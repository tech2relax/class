import { track } from "./analytics.js";
const API = "https://example.com/api/data";
function init() { console.log("init"); }
document.addEventListener("DOMContentLoaded", init);
fetch(API).then((r) => r.json());
