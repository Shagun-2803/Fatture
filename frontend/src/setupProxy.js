// Create React App loads this file automatically in `npm start` (dev only).
// It forwards /api and /media requests from the dev server (port 3000) to
// Django, so the browser only talks to one origin and the code can use
// relative URLs like axios.get('/api/invoices/').
//
// Locally Django runs on localhost:8000; inside docker-compose the backend
// service is reachable as http://backend:8000 (set via API_PROXY_TARGET).
const { createProxyMiddleware } = require('http-proxy-middleware');

const target = process.env.API_PROXY_TARGET || 'http://localhost:8000';

module.exports = function (app) {
  app.use(['/api', '/media'], createProxyMiddleware({ target, changeOrigin: false }));
};
