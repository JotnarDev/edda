import './app.css';
import { mount } from 'svelte';
import App from './App.svelte';
import { api } from './lib/api.js';
import { app } from './lib/state.svelte.js';

// What is switched on in this server (AI, translations, Skald, Navidrome...) decides what the interface shows.
const [cfg, me] = await Promise.all([api('/api/config'), api('/api/me')]);
app.cfg = cfg;
app.me = me;
mount(App, { target: document.getElementById('app') });
// Installable on the phone's home screen (browsers only allow it over HTTPS or on localhost).
if (import.meta.env.PROD) navigator.serviceWorker?.register('/sw.js').catch(() => {});
