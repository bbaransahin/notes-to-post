'use strict';
const toggle=document.getElementById('theme');
function dark(){return document.documentElement.dataset.theme?document.documentElement.dataset.theme==='dark':matchMedia('(prefers-color-scheme: dark)').matches;}
function label(){toggle?.setAttribute('aria-label',`Switch to ${dark()?'light':'dark'} theme`);}
label();
toggle?.addEventListener('click',()=>{const theme=dark()?'light':'dark';document.documentElement.dataset.theme=theme;try{localStorage.setItem('notes-theme',theme);}catch{}label();});
matchMedia('(prefers-color-scheme: dark)').addEventListener('change',label);
const search=document.getElementById('search');
search?.addEventListener('input',()=>{const query=search.value.trim().toLocaleLowerCase();let visible=0;document.querySelectorAll('.entry').forEach(entry=>{entry.hidden=!entry.dataset.search.includes(query);if(!entry.hidden)visible++;});document.getElementById('no-results').hidden=visible>0;document.getElementById('search-status').textContent=`${visible} notes found`;});
