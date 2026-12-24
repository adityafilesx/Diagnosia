// This status selects the initial screen only. The shared app always obtains
// its own authenticated profile and the API enforces every permission.
export async function signedIn() {
  const response = await fetch('/api/auth/session', {
    cache: 'no-store',
    headers: { 'X-Curai-Background': '1' },
  });
  if (!response.ok) throw new Error('Could not verify the session');
  return (await response.json()).authenticated === true;
}
