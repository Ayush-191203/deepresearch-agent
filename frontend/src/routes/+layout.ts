// Home is prerendered for a fast first paint; dynamic run pages are client-rendered via the
// SPA fallback (200.html), which keeps hosting a pure static site.
export const prerender = true;
export const trailingSlash = 'never';
