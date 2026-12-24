const message = document.querySelector('#slot-inactive-message');
if (new URLSearchParams(location.search).get('code')) {
  import('../js/slot.js').catch(() => {
    document.querySelector('#slot-inactive').hidden = false;
  });
} else {
  const hindi = document.createElement('span');
  hindi.lang = 'hi';
  hindi.textContent = 'बुकिंग का क्यूआर कोड स्कैन करें या रिसेप्शन से नया लिंक माँगें।';
  message.replaceChildren('Scan the booking QR code or ask reception for a new link. / ', hindi);
  document.querySelector('#slot-inactive').hidden = false;
}
