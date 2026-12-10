import {defineConfig} from '@playwright/test';
export default defineConfig({
 testDir:'./tests',testMatch:['browser-smoke.spec.mjs','public-board.spec.mjs'],
 workers:1,retries:0,timeout:30000,reporter:'list',
 use:{baseURL:'http://127.0.0.1:4173',browserName:'chromium',serviceWorkers:'block'},
 webServer:[
  {command:'npm exec vite -- preview --host 127.0.0.1 --port 4173 --strictPort',url:'http://127.0.0.1:4173',reuseExistingServer:false,timeout:30000},
  {command:'npm exec vite -- preview public-board --host 127.0.0.1 --port 4174 --strictPort',url:'http://127.0.0.1:4174',reuseExistingServer:false,timeout:30000}
 ]
});
