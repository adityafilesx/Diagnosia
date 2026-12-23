// Prescription Analyzer. Nothing is explained until the patient has confirmed it. The server keeps
// its own copy of what was read and says which medicines can be ticked (`confirmable`); this page
// sends back only which cards were ticked, so the server never relies on the page for what was read.
import { api, h, plural, readAloud, show, toast } from './ui.js';

const LEGIBILITY_NOTE = {
    unsure: 'We are not sure about this one. Please check it carefully.',
    unreadable: "We couldn't read this. Please ask your pharmacist.",
};
const LANGUAGES = [['hi-IN', 'हिन्दी'], ['en-IN', 'English']];

function medicineCheckText(match) {
    if (!match) return null;
    const contains = match.contains ? ` It contains ${match.contains}.` : '';
    if (match.status === 'found') return `Found in our medicine list.${contains}`;
    if (match.status === 'close') return `Did you mean ${match.name}?${contains}`;
    if (match.status === 'not_found') return "This name isn't in our medicine list.";
    if (match.status === 'unchecked') return 'We could not check this name against a list. Compare it with your prescription letter by letter.';
    return null;
}

const FIELD_WORDS = { name: 'name', dose: 'dose', frequency: 'how often', day_pattern: 'daily pattern', duration: 'how long', notes: 'notes' };

// When the photo was read twice and the readings disagree, both are shown. Neither is chosen:
// the patient checks the paper.
function otherReading(medicine, fieldWords = FIELD_WORDS) {
    if (medicine.only_in_one_reading) {
        return h('p', {}, h('mark', {}, 'We read your photo twice and only one reading found this medicine. Check it against your prescription.'));
    }
    const different = Object.entries(medicine.differs || {});
    if (!different.length) return null;
    return h('p', {}, h('mark', {}, 'We read your photo twice and the readings differ. Check your prescription.'),
        h('ul', {}, different.map(([key, value]) => h('li', {}, `${fieldWords[key] || key}: the other reading said "${value || 'nothing'}"`))));
}

// The patient's own photos, shown beside each card so the reading can be compared with the paper.
// They are local object addresses made in this browser: nothing here uploads them.
let photoAddresses = [];

function forgetPhotos() {
    photoAddresses.forEach((address) => URL.revokeObjectURL(address));
    photoAddresses = [];
}

function rememberPhotos(files) {
    forgetPhotos();
    photoAddresses = [...files].map((photo) => URL.createObjectURL(photo));
}

function photoStrip() {
    if (!photoAddresses.length) return null;
    return h('div', { class: 'rx-photos' }, photoAddresses.map((address, number) => {
        const image = h('img', { src: address, alt: `Your photo ${number + 1} of the prescription`, loading: 'lazy' });
        const toggle = h('button', { type: 'button', class: 'rx-photo', 'aria-expanded': 'false', 'aria-label': `Photo ${number + 1}: make larger or smaller` }, image);
        toggle.addEventListener('click', () => {
            const large = toggle.classList.toggle('large');
            toggle.setAttribute('aria-expanded', String(large));
        });
        return toggle;
    }));
}

function tickBox(index) {
    return h('label', { class: 'tick' }, h('input', { type: 'checkbox', 'data-index': index }), 'This matches my prescription');
}

// While reminders are held: every field on its own line, notes included, and each unread one named.
function heldCard(medicine, index) {
    const readable = Boolean(medicine.confirmable);
    const doubtful = Object.keys(FIELD_WORDS).some((key) => medicine[key].legibility !== 'clear');
    return h('div', { class: `medicine-card with-photo rx-written ${readable ? (doubtful ? 'unsure' : 'clear') : 'unreadable'}` },
        h('div', {},
            h('strong', {}, medicine.name.value || 'A medicine we could not read'),
            nameCheck(medicine, HELD_BOTH),
            writtenLines(medicine, HELD_BOTH),
            medicine.name.value.trim() && medicineCheckText(medicine.match) && h('p', {}, medicineCheckText(medicine.match)),
            readable ? null : h('p', {}, h('mark', {}, LEGIBILITY_NOTE.unreadable)),
            otherReading(medicine, { ...FIELD_WORDS, day_pattern: 'marks' }),
            readable && tickBox(index)),
        photoStrip());
}

function medicineCard(medicine, index) {
    const worst = [medicine.name, medicine.frequency, medicine.dose, medicine.duration]
        .some((field) => field.legibility === 'unsure') ? 'unsure' : 'clear';
    // The server's rule, the same one it applies before explaining anything.
    const readable = Boolean(medicine.confirmable);
    const state = readable ? worst : 'unreadable';
    const written = [medicine.dose.value, medicine.frequency.value, medicine.day_pattern.value, medicine.duration.value]
        .filter(Boolean).join(', ');
    return h('div', { class: `medicine-card with-photo ${state}` },
        h('div', {},
            h('strong', {}, medicine.name.value || 'A medicine we could not read'),
            written && h('p', {}, `As written: ${written}`),
            medicine.plain && h('p', { class: 'rx-plain' }, medicine.plain),
            // A card with no name has nothing to check, so it says nothing about the list.
            medicine.name.value.trim() && medicineCheckText(medicine.match) && h('p', {}, medicineCheckText(medicine.match)),
            LEGIBILITY_NOTE[state] && h('p', {}, h('mark', {}, LEGIBILITY_NOTE[state])),
            otherReading(medicine),
            readable && tickBox(index)),
        photoStrip());
}

// Which cards the patient ticked, by their place in the reading.
function tickedCards(list) {
    return [...list.querySelectorAll('input:checked')].map((tick) => Number(tick.dataset.index));
}

function listenButton(text, language, label = 'Listen', silent = 'Audio unavailable') {
    const button = h('button', { type: 'button', class: 'quiet no-print' }, label);
    button.addEventListener('click', async () => {
        button.disabled = true;
        const spoken = await readAloud(text, language);
        if (!spoken) button.textContent = silent;
        button.disabled = false;
    });
    return button;
}

function listCard(title, items, language) {
    return h('div', { class: 'sheet' },
        h('h2', {}, title),
        h('ul', {}, items.map((item) => h('li', {}, item))),
        language && listenButton(items.join('. ').slice(0, 2400), language));
}

function saveButton(readingId, confirmed) {
    const button = h('button', { type: 'button', class: 'quiet no-print' }, 'Save to my record');
    button.addEventListener('click', async () => {
        button.disabled = true;
        try {
            await api('/api/prescription/save', { method: 'POST', body: { reading_id: readingId, confirmed: confirmed } });
            button.textContent = 'Saved to your record';
        } catch (error) {
            toast(error.message, true);
            button.disabled = false;
        }
    });
    return h('div', { class: 'sheet no-print' },
        h('p', {}, 'Keep the medicines you ticked in your record, so your doctors can see them. Your photo is not kept.'),
        button);
}
// Saves the calendar file the server built. Any calendar app can open it; nothing is sent anywhere.
function downloadIcs(icsText) {
    const blob = new Blob([icsText], { type: 'text/calendar;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = h('a', { href: url, download: 'curai-schedule.ics' });
    document.body.append(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
}

const SLOT_LABELS = { morning: 'Morning', afternoon: 'Afternoon', night: 'Night' };

// "days 1–5", "from day 6, no end date written", or "5 days". Never a length nobody wrote.
function courseWords(part) {
    if (part.no_end_date || !part.duration_days) {
        return part.first_day > 1 ? `from day ${part.first_day}, no end date written` : 'no end date written';
    }
    return part.first_day > 1 || part.last_day !== part.duration_days ? `days ${part.first_day}–${part.last_day}` : plural(part.duration_days, 'day');
}

function medicineLine(item) {
    return h('li', {},
        h('strong', {}, item.name),
        item.quantity ? ` — ${item.quantity}` : '',
        item.food ? `, ${item.food}` : '',
        item.purpose ? h('em', {}, ` (${item.purpose})`) : '',
        item.assumed ? h('span', { class: 'muted' }, " · usual time, the prescription doesn't say") : '',
        item.no_end_date ? h('span', { class: 'muted' }, ' · No end date written. Ask your doctor how long to take it.') : '');
}

// The one schedule: a table of what to take when, the reminder times, and the same thing as a
// calendar file. `request` is what the server needs to rebuild it for other times.
function scheduleView(schedule, language, request, onHeld) {
    const slots = schedule.slots || {};
    const asNeeded = schedule.as_needed || [];
    const unscheduled = schedule.unscheduled || [];
    if (!Object.keys(slots).length && !asNeeded.length && !unscheduled.length) return null;

    const sheet = h('div', { class: 'sheet' });
    const startInput = h('input', { type: 'date', value: schedule.start_date });
    const timeInputs = Object.fromEntries(Object.keys(SLOT_LABELS).map((slot) => [slot, h('input', { type: 'time', value: schedule.times[slot] })]));
    const update = h('button', { type: 'button', class: 'quiet' }, 'Update times');
    update.addEventListener('click', async () => {
        update.disabled = true;
        try {
            const times = Object.fromEntries(Object.entries(timeInputs).filter(([, input]) => input.value).map(([slot, input]) => [slot, input.value]));
            const updated = await api('/api/prescription/calendar', { method: 'POST', body: { ...request, language, start_date: startInput.value, times } });
            sheet.replaceWith(scheduleView(updated, language, request, onHeld));
        } catch (error) {
            // Switched off since this page was drawn: what it shows is taken away, not left standing.
            if (error.detail?.code === 'feature_held') {
                onHeld(error.detail.held);
                return;
            }
            toast(error.message, true);
            update.disabled = false;
        }
    });

    const rows = Object.keys(SLOT_LABELS).filter((slot) => slots[slot]).flatMap((slot) => slots[slot].segments.map((part) => h('tr', {},
        h('th', { scope: 'row' }, SLOT_LABELS[slot], h('div', { class: 'muted' }, slots[slot].time)),
        // A medicine that isn't for every day says so above its name, where it can't be missed.
        h('td', {}, part.repeat ? h('p', {}, h('mark', {}, part.repeat)) : '',
            h('ul', { class: 'plain' }, part.medicines.map(medicineLine))),
        h('td', {}, courseWords(part), part.repeat && part.count ? h('div', { class: 'muted' }, `${plural(part.count, 'time')} in all`) : ''))));

    sheet.append(
        h('h2', {}, 'Your schedule'),
        rows.length ? h('div', { class: 'table-scroll' }, h('table', { class: 'schedule-table' },
            h('thead', {}, h('tr', {}, h('th', { scope: 'col' }, 'When'), h('th', { scope: 'col' }, 'Medicines'), h('th', { scope: 'col' }, 'For how long'))),
            h('tbody', {}, rows))) : '',
        asNeeded.length ? h('div', {},
            h('h3', {}, 'Only when needed (no reminder)'),
            h('ul', {}, asNeeded.map((item) => h('li', {}, h('strong', {}, item.name), item.dose ? ` ${item.dose}` : '', item.purpose ? h('em', {}, ` (${item.purpose})`) : '')))) : '',
        unscheduled.length ? h('div', {},
            h('h3', {}, 'No time set. Ask your doctor or pharmacist when to take these'),
            h('ul', {}, unscheduled.map((item) => h('li', {}, h('strong', {}, item.name), item.reason ? ` — ${item.reason}` : '')))) : '',
        rows.length ? h('div', { class: 'schedule-controls no-print' },
            h('label', {}, 'Start date', startInput),
            ...Object.entries(SLOT_LABELS).map(([slot, label]) => h('label', {}, `${label} reminder`, timeInputs[slot])),
            update) : '',
        schedule.ics ? h('div', { class: 'row no-print', style: 'margin-top:12px' },
            h('button', { type: 'button', onclick: () => downloadIcs(schedule.ics) }, 'Download reminders (.ics)'),
            h('span', { class: 'muted' }, 'Open the file in your phone or computer calendar to set the reminders.')) : '');
    return sheet;
}

// While medicine times and reminders are held for patient safety, the patient gets the doctor's own
// words and nothing Curai worked out from them. The server decides, and sends only these fields.
const HELD_WORDS = {
    'en-IN': {
        heading: 'Your medicines', written: 'Written by your doctor', overall: 'For the whole prescription',
        pharmacist: 'Please ask your pharmacist or doctor about', listen: 'Listen', silent: 'Audio unavailable',
        unsure: 'We are not sure we read this correctly. Check it against your paper prescription.',
        unsureOverall: 'We may have missed or misread part of this. Check it against your paper prescription.',
        unread: "We couldn't read", stop: '.',
        askHow: "Don't guess. Ask your doctor or pharmacist today how to take it.",
        checkPaper: 'Check your paper prescription and ask what it says.',
        checkPaperAndKeepDoses: "Check your paper prescription and ask what it says. Don't skip a dose because of this.",
        askNote: 'Check your paper prescription and ask your doctor or pharmacist today what it says.',
        unreadDate: "We couldn't read the date. Ask the clinic.",
        anotherReason: "Your doctor may be giving a medicine for another reason. Don't stop it without asking.",
        fields: { dose: 'Dose', frequency: 'How often', day_pattern: 'Marks', duration: 'How long', notes: 'Notes' },
        whole: { doctor_notes: "Your doctor's notes", follow_up_date: 'Next appointment' },
    },
    'hi-IN': {
        heading: 'आपकी दवाइयाँ', written: 'आपके डॉक्टर ने लिखा है', overall: 'पूरे पर्चे के लिए',
        pharmacist: 'इनके बारे में अपने फार्मासिस्ट या डॉक्टर से पूछें', listen: 'सुनें', silent: 'आवाज़ उपलब्ध नहीं है',
        unsure: 'हमें पक्का नहीं कि यह सही पढ़ा गया। इसे अपने काग़ज़ के पर्चे से मिलाएँ।',
        unsureOverall: 'हो सकता है इसका कोई हिस्सा छूट गया हो या ग़लत पढ़ा गया हो। इसे अपने काग़ज़ के पर्चे से मिलाएँ।',
        unread: 'हम यह नहीं पढ़ पाए', stop: '।',
        askHow: 'अंदाज़ा न लगाएँ। आज ही अपने डॉक्टर या फार्मासिस्ट से पूछें कि इसे कैसे लेना है।',
        checkPaper: 'अपना काग़ज़ का पर्चा देखें और पूछें कि उसमें क्या लिखा है।',
        checkPaperAndKeepDoses: 'अपना काग़ज़ का पर्चा देखें और पूछें कि उसमें क्या लिखा है। इस वजह से कोई खुराक न छोड़ें।',
        askNote: 'अपना काग़ज़ का पर्चा देखें और आज ही अपने डॉक्टर या फार्मासिस्ट से पूछें कि उसमें क्या लिखा है।',
        unreadDate: 'हम तारीख नहीं पढ़ पाए। क्लिनिक से पूछें।',
        anotherReason: 'हो सकता है डॉक्टर कोई दवा किसी और वजह से दे रहे हों। बिना पूछे उसे बंद न करें।',
        fields: { dose: 'खुराक', frequency: 'कितनी बार', day_pattern: 'निशान', duration: 'कितने समय तक', notes: 'नोट' },
        whole: { doctor_notes: 'आपके डॉक्टर के नोट', follow_up_date: 'अगली मुलाक़ात' },
    },
};

// The medicines are checked before a language is chosen, so that step says everything in both.
function inBoth(english, hindi, glue = ' ') {
    if (typeof english === 'string') return `${english}${glue}${hindi}`;
    return Object.fromEntries(Object.keys(english).map((key) => [key, inBoth(english[key], hindi[key], typeof english[key] === 'string' ? glue : ' / ')]));
}
const HELD_BOTH = inBoth(HELD_WORDS['en-IN'], HELD_WORDS['hi-IN']);
for (const key of ['overall', 'unread']) HELD_BOTH[key] = inBoth(HELD_WORDS['en-IN'][key], HELD_WORDS['hi-IN'][key], ' / ');
HELD_BOTH.stop = '.';

function heldMessage(text, language, extra = '') {
    const words = HELD_WORDS[language];
    return h('div', { class: 'banner warn', role: 'note', lang: language.slice(0, 2) },
        h('p', { class: 'rx-held-message' }, text), extra ? h('p', { class: 'rx-held-message' }, extra) : null,
        listenButton(`${text} ${extra}`.trim(), language, words.listen, words.silent));
}

function isUnread(field) {
    return field.legibility === 'unreadable' || (field.legibility === 'unsure' && !field.value.trim());
}

// One field as the doctor wrote it. A field nobody wrote is left out, and an unread one is named below.
function writtenWords(field, label, unsure) {
    if (isUnread(field) || !field.value.trim()) return null;
    return h('p', {}, h('span', { class: 'muted' }, `${label}: `), field.value,
        field.legibility === 'clear' ? null : h('span', {}, ' ', h('mark', {}, unsure)));
}

// The fields we couldn't read, named together with one piece of advice, because leaving them out would
// make the prescription look complete. The advice never says to wait before a dose or to carry on.
function unreadWords(fields, labels, words, advice) {
    const names = Object.keys(labels).filter((key) => isUnread(fields[key])).map((key) => labels[key]);
    return names.length ? h('p', {}, h('mark', {}, `${words.unread}: ${names.join(', ')}${words.stop} ${advice}`)) : null;
}

function writtenLines(medicine, words) {
    const { duration, notes, ...howToTake } = words.fields;
    const how = unreadWords(medicine, howToTake, words, words.askHow);
    return [
        ...Object.entries(words.fields).map(([key, label]) => writtenWords(medicine[key], label, words.unsure)),
        how,
        // "Don't skip a dose" would be wrong beside an unread "how often": a weekly medicine could be taken daily.
        unreadWords(medicine, { duration }, words, how ? words.checkPaper : words.checkPaperAndKeepDoses),
        unreadWords(medicine, { notes }, words, words.askNote), // a note may say which days, so nothing about doses
    ].filter(Boolean);
}

// Sits right under the name, so it is clear what isn't certain.
function nameCheck(medicine, words) {
    return medicine.name.legibility === 'unsure' ? [h('p', {}, h('mark', {}, words.unsure))] : [];
}

function wholeLines(reading, words) {
    const { doctor_notes: notes, follow_up_date: next } = words.whole;
    return [
        writtenWords(reading.doctor_notes, notes, words.unsureOverall),
        unreadWords(reading, { doctor_notes: notes }, words, words.askNote),
        writtenWords(reading.follow_up_date, next, words.unsureOverall),
        isUnread(reading.follow_up_date) ? h('p', {}, h('span', { class: 'muted' }, `${next}: `), h('mark', {}, words.unreadDate)) : null,
    ].filter(Boolean);
}

// A pause after each line, without doubling the mark a line already ends with.
function asSentences(lines) {
    return lines.map((line) => (/[.:?!।]$/.test(line.trim()) ? line.trim() : `${line.trim()}.`)).join(' ');
}

// What "Listen" says for a card is read back from the card, so it can't say more than the page does.
function heldListen(shown, message, language) {
    const words = HELD_WORDS[language];
    return listenButton(asSentences([...shown.map((line) => line.textContent), message]), language, words.listen, words.silent);
}

function heldMedicine(medicine, message, language) {
    const words = HELD_WORDS[language];
    const shown = [
        h('strong', {}, medicine.name),
        ...nameCheck(medicine.written, words),
        h('p', {}, `${words.written}:`),
        ...writtenLines(medicine.written, words),
        h('p', {}, medicine.purpose),
    ];
    return h('div', { class: 'medicine-card rx-written' }, shown, heldListen(shown, `${words.anotherReason} ${message}`, language));
}

function heldView(data, language, reading, confirmed) {
    const words = HELD_WORDS[language];
    const lang = language.slice(0, 2);
    const whole = wholeLines(reading, words);
    return [
        heldMessage(data.held_message, language, data.guidance ? words.anotherReason : ''),
        data.guidance && h('div', { class: 'sheet', lang },
            h('h2', {}, words.heading),
            data.guidance.medicines.map((medicine) => heldMedicine(medicine, data.held_message, language))),
        whole.length > 0 && h('div', { class: 'sheet rx-written', lang }, h('h2', {}, words.overall), whole,
            heldListen(whole, data.held_message, language)),
        data.ask_pharmacist.length > 0 && listCard(words.pharmacist, data.ask_pharmacist),
        confirmed.length > 0 && saveButton(reading.reading_id, confirmed),
    ];
}

function resultsView(data, language, reading, confirmed, onHeld) {
    if (data.held_message) return heldView(data, language, reading, confirmed);
    const guidance = data.guidance;
    // What the server needs to rebuild the schedule when the patient changes the reminder times.
    const request = { reading_id: reading.reading_id, confirmed: confirmed, guidance, plan: data.plan };
    return [
        guidance && h('div', { class: 'sheet', lang: language.slice(0, 2) },
            h('h2', { lang: 'en' }, 'Your medicines'),
            guidance.medicines.map((medicine) => h('div', { class: 'medicine-card' },
                h('strong', {}, medicine.name),
                medicine.purpose && h('p', {}, medicine.purpose),
                h('p', {}, medicine.how_to_take),
                // The rules' own reading of the prescription, beside the sentence above, so the two can be compared.
                (medicine.decoded || medicine.as_written) && h('p', { class: 'muted', lang: 'en' },
                    medicine.as_written ? `As written: ${medicine.as_written}. ` : '',
                    medicine.decoded ? `That means: ${medicine.decoded}.` : ''),
                medicine.directions_rejected && h('p', { lang: 'en' }, h('mark', {}, "We left out the AI's wording for this one because it didn't match your prescription.")),
                listenButton(`${medicine.name}. ${medicine.purpose} ${medicine.how_to_take}`, language)))),
        scheduleView(data.schedule, language, request, onHeld),
        reading.follow_up_date.value && listCard('Next appointment', [reading.follow_up_date.value]),
        data.ask_pharmacist.length > 0 && listCard('Please ask your pharmacist or doctor about', data.ask_pharmacist),
        confirmed.length > 0 && saveButton(reading.reading_id, confirmed),
    ];
}

// The same words and version as backend/records/consent.py (a test checks they match).
const CONSENT_VERSION = '2026-11-21';
const CONSENT_TEXT = "I agree to my photo being sent to outside AI services to read it. Curai doesn't keep the photo.";

const NO_LIST = "Medicine names can't be checked against a list on this server right now, so a misread name won't be flagged. Compare every name with your prescription, and ask your pharmacist if any looks wrong.";

export function renderPrescription(container, context) {
    forgetPhotos();
    const stages = ['Add photos', 'Check medicines', 'Read explanation'];
    const progress = h('ol', { class: 'workflow-steps no-print', 'aria-label': 'Prescription steps' });
    const setStep = (active) => show(progress, stages.map((label, index) => h('li', { 'aria-current': index === active ? 'step' : null }, label)));
    setStep(0);
    const stepOne = h('div', {});
    const stepTwo = h('div', {});
    const stepThree = h('div', {});
    const photos = h('input', { type: 'file', name: 'images', accept: 'image/jpeg,image/png', multiple: true, required: true });
    const preview = h('div', { class: 'upload-preview' });
    photos.addEventListener('change', () => {
        photos.setCustomValidity(photos.files.length > 4 ? 'Choose up to 4 photos of one prescription.' : '');
        // Clear the previous reading before replacing its source photos.
        show(stepOne); show(stepTwo); show(stepThree); setStep(0);
        rememberPhotos(photos.files);
        show(preview, photoStrip());
    });
    const consent = h('input', { type: 'checkbox', required: true });
    const readButton = h('button', { type: 'submit' }, 'Read my prescription');

    const showConfirm = (reading) => {
        setStep(1);
        const list = h('div', {}, reading.medicines.map(reading.reminders_held ? heldCard : medicineCard));
        const whole = reading.reminders_held ? wholeLines(reading, HELD_BOTH) : [];
        const language = h('select', {}, LANGUAGES.map(([value, label]) => h('option', { value, lang: value.slice(0, 2) }, label)));
        const explain = h('button', { type: 'button' }, 'Explain my prescription');
        const forgetWorkedOut = () => list.querySelectorAll('.rx-plain').forEach((line) => line.remove());
        const onHeld = (messages) => {
            forgetWorkedOut();
            show(stepThree, heldMessage(messages[language.value], language.value));
            stepThree.scrollIntoView({ behavior: 'smooth' });
        };
        explain.addEventListener('click', async () => {
            explain.disabled = true;
            explain.textContent = 'Explaining...';
            try {
                const notes = reading.doctor_notes.legibility === 'unreadable' ? '' : reading.doctor_notes.value;
                const confirmed = tickedCards(list);
                const data = await api('/api/prescription/explain', {
                    method: 'POST',
                    body: { reading_id: reading.reading_id, confirmed: confirmed, language: language.value, doctor_notes: notes.slice(0, 2000) },
                });
                if (data.held_message) forgetWorkedOut();
                show(stepThree, resultsView(data, language.value, reading, confirmed, onHeld));
                setStep(2);
                stepThree.scrollIntoView({ behavior: 'smooth' });
            } catch (error) {
                toast(error.message, true);
            }
            explain.disabled = false;
            explain.textContent = 'Explain my prescription';
        });
        show(stepTwo, h('div', { class: 'sheet' },
            h('h2', {}, 'Check what we read'),
            h('p', { class: 'lede' }, "Tick each medicine that matches your prescription. Anything you don't tick goes to your pharmacist's list and isn't explained."),
            reading.names_checked === false ? h('div', { class: 'banner danger', role: 'status' }, NO_LIST) : null,
            photoAddresses.length ? h('p', { class: 'muted' }, 'Your photo is beside each medicine so you can compare. Tap it to make it larger. It stays on this device.') : null,
            whole.length ? h('div', { class: 'medicine-card rx-written' }, h('strong', {}, HELD_BOTH.overall), whole) : null,
            list,
            h('label', {}, 'Explain it in', language),
            h('div', { class: 'row' }, explain)));
        stepTwo.scrollIntoView({ behavior: 'smooth' });
    };

    const upload = h('form', {
        class: 'stack',
        onsubmit: async (event) => {
            event.preventDefault();
            show(stepOne);
            show(stepTwo);
            show(stepThree);
            setStep(0);
            readButton.disabled = true;
            readButton.textContent = 'Reading...';
            const body = new FormData();
            rememberPhotos(photos.files);
            show(preview, photoStrip());
            [...photos.files].forEach((photo) => body.append('images', photo));
            body.append('consent', consent.checked);
            body.append('consent_version', CONSENT_VERSION);
            try {
                const reading = await api('/api/prescription/read', { method: 'POST', form: body });
                if (!reading.is_prescription) {
                    show(stepOne, h('p', { class: 'error', role: 'alert' }, "This doesn't look like a prescription. Please try another photo."));
                } else if (!reading.medicines.length) {
                    show(stepOne, h('p', { class: 'error', role: 'alert' }, "We couldn't find any medicines in this photo. Please take a clearer one."));
                } else {
                    showConfirm(reading);
                }
            } catch (error) {
                show(stepOne, h('p', { class: 'error', role: 'alert' }, error.message));
            }
            readButton.disabled = false;
            readButton.textContent = 'Read my prescription';
        },
    },
    h('label', {}, 'Photos of your prescription (JPG or PNG). Add the front and back if both have writing, up to 4 photos.', photos),
    preview,
    h('label', { class: 'tick consent-row' }, consent, CONSENT_TEXT),
    readButton);

    show(container,
        h('h1', {}, 'Prescription Analyzer'),
        h('p', { class: 'lede' }, 'Reads your prescription and says what each medicine is for. It never changes a dose.'),
        progress,
        context?.config?.medicine_list_ready === false ? h('div', { class: 'banner danger no-print', id: 'no-medicine-list', role: 'status' }, NO_LIST) : null,
        h('div', { class: 'sheet no-print' }, h('h2', {}, 'Add your prescription'),
            h('p', { class: 'muted' }, 'Use a clear, well-lit photo with all medicine names and directions visible. You will check the reading before anything is explained.'), upload),
        stepOne, stepTwo, stepThree,
        h('p', { class: 'muted no-print' }, h('a', { href: 'prescription_analyzer_hiw.html' }, 'How it works')));
}
