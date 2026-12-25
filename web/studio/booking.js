if (new URLSearchParams(location.search).get('code')) {
  import('../js/slot.js');
} else {
  document.querySelector('#slot-inactive-message').textContent =
    'Scan the booking QR code or ask reception for a new link. / बुकिंग का क्यूआर कोड स्कैन करें या रिसेप्शन से नया लिंक माँगें।';
  document.querySelector('#slot-inactive').hidden = false;
}
