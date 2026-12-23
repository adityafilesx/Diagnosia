// Draws the real Prescription Analyzer and Settings pages in Node, with a very small stand-in for the
// browser, so pytest can check what a person would see and hear. It proves nothing about layout.
//   node render_page.mjs <folder with web/js/care> < {"page", "read", "explain", "calendar", "settings", "language", ...}
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const job = JSON.parse(readFileSync(0, 'utf8'));
const spoken = [];
const sent = [];

class Node {
    constructor(tag) {
        Object.assign(this, { nodeType: 1, tagName: tag, childNodes: [], parent: null, attributes: {}, listeners: {}, className: '', id: '', disabled: false, checked: false, value: '', type: '', files: [], hidden: false, lang: '', href: '', src: '', required: false });
        this.dataset = new Proxy(this, { get: (node, key) => node.attributes[`data-${String(key)}`] });
        this.classList = { add: (name) => { this.className += ` ${name}`; }, remove: () => {}, toggle: () => true };
    }
    append(...children) { children.forEach((child) => { const node = child.nodeType ? child : new Text(child); node.remove?.(); node.parent = this; this.childNodes.push(node); }); }
    replaceChildren(...children) { this.childNodes = []; this.append(...children); }
    remove() { if (this.parent) this.parent.childNodes = this.parent.childNodes.filter((child) => child !== this); this.parent = null; }
    replaceWith(other) { const list = this.parent.childNodes; other.parent = this.parent; list[list.indexOf(this)] = other; }
    setAttribute(key, value) { if (key === 'class') this.className = value; else this.attributes[key] = String(value); }
    addEventListener(name, run) { (this.listeners[name] ||= []).push(run); }
    async fire(name) { for (const run of this.listeners[name] || []) await run({ target: this, preventDefault() {} }); }
    click() { return this.fire('click'); }
    scrollIntoView() {}
    focus() {}
    setCustomValidity() {}
    get textContent() { return this.childNodes.map((child) => child.textContent).join(''); }
    set textContent(text) { this.childNodes = [new Text(text)]; }
    get all() { return this.childNodes.flatMap((child) => (child.nodeType === 1 ? [child, ...child.all] : [])); }
    matches(selector) {
        return selector.split(',').some((part) => {
            const [, tag, name, attribute, wanted, state] = part.trim().match(/^([a-z0-9]*)(?:\.([\w-]+))?(?:\[([\w-]+)(?:="([^"]*)")?\])?(?::(\w+))?$/);
            return (!tag || this.tagName === tag) && (!name || this.className.split(' ').includes(name))
                && (!attribute || (wanted === undefined ? attribute in this.attributes : this.attributes[attribute] === wanted))
                && (!state || this[state]);
        });
    }
    querySelectorAll(selector) { return this.all.filter((node) => node.matches(selector)); }
    querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
}
class Text {
    constructor(text) { this.nodeType = 3; this.textContent = String(text); }
}

const body = new Node('body');
const toast = new Node('div');
globalThis.document = { body, activeElement: null, createElement: (tag) => new Node(tag), createElementNS: (_ns, tag) => new Node(tag), createTextNode: (text) => new Text(text), getElementById: () => toast };
globalThis.window = { addEventListener() {}, location: { hash: '' }, speechSynthesis: { cancel() {}, speak: (words) => spoken.push(words.text) } };
globalThis.SpeechSynthesisUtterance = class { constructor(text) { this.text = text; } };
globalThis.FormData = class { append() {} };
globalThis.Audio = class { async play() {} };
URL.createObjectURL = () => 'blob:local';
URL.revokeObjectURL = () => {};
globalThis.fetch = async (path, options = {}) => {
    if (path.endsWith('/speak')) { spoken.push(JSON.parse(options.body).text); return { ok: true, status: 200, blob: async () => ({}) }; }
    const name = path.split('/').pop();
    if (options.body && typeof options.body === 'string') sent.push([name, JSON.parse(options.body)]);
    const { status = 200, body: answer } = job[name];
    return { ok: status < 300, status, text: async () => JSON.stringify(answer) };
};

const load = (name) => import(pathToFileURL(`${process.argv[2]}/${name}.js`).href);
const button = (root, ...labels) => root.querySelectorAll('button').filter((node) => labels.includes(node.textContent));
// What is shown, one line for each paragraph, heading, name, list item and label, in page order.
const lines = (root) => root.querySelectorAll('p,h1,h2,h3,strong,li,label,th').map((node) => node.textContent);
const container = new Node('main');
const result = { spoken, sent };

if (job.page === 'settings') {
    await (await load('settings')).renderSettings(container, { me: { first_name: 'A', last_name: 'B' }, reloadConfig: async () => {}, refresh() {} });
    await container.querySelector('[data-tab="held"]').click();
    result.held = lines(container.querySelector('.tab-panel'));
} else {
    (await load('prescription')).renderPrescription(container, { config: {} });
    const [stepOne, stepTwo, stepThree] = container.childNodes.slice(-4, -1);
    await container.querySelector('form').fire('submit');
    result.confirm = lines(stepTwo);
    stepTwo.querySelectorAll('input').forEach((tick) => { tick.checked = true; });
    stepTwo.querySelector('select').value = job.language;
    await button(stepTwo, 'Explain my prescription')[0].click();
    if (job.calendar) await button(stepThree, 'Update times')[0].click();
    result.confirmAfter = lines(stepTwo);
    result.results = lines(stepThree);
    result.largest = stepThree.querySelectorAll('.rx-held-message').length;
    result.error = toast.textContent || stepOne.textContent;
    for (const listen of button(stepThree, 'Listen', 'सुनें')) await listen.click();
}
process.stdout.write(JSON.stringify(result));
