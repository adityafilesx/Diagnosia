import { STAGES } from '../js/care/catalogue.js';
import { steps } from './steps.js';

function element(name, text) {
  const node = document.createElement(name);
  node.textContent = text;
  return node;
}

for (const stage of STAGES) {
  for (const tool of stage.tools) {
    const jump = element('a', tool.label);
    jump.href = '#' + tool.id;
    document.querySelector('#links').append(jump);
    const chapter = document.createElement('section');
    chapter.id = tool.id;
    const image = document.createElement('span');
    image.className = 'instrument';
    image.dataset.shape = tool.id;
    image.setAttribute('aria-hidden', 'true');
    const content = document.createElement('div');
    const list = document.createElement('ol');
    for (const line of steps[tool.id]) list.append(element('li', line));
    const go = element('a', 'Open ' + tool.label + ' →');
    go.href = 'care.html#/' + tool.id;
    go.className = 'primary';
    content.append(
      Object.assign(element('small', stage.title), { className: 'eyebrow' }),
      element('h2', tool.label),
      list,
      go,
    );
    chapter.append(image, content);
    document.querySelector('#chapters').append(chapter);
  }
}
document.fonts.ready.then(() => document.getElementById(location.hash.slice(1))?.scrollIntoView());
