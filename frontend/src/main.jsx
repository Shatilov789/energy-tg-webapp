import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import App from './App';
import './styles/global.css';

// Telegram draws its own header and overscroll area: paint them in the page background (DESIGN.md --bg).
const webApp = window.Telegram?.WebApp;
webApp?.setHeaderColor?.('#F4F3EF');
webApp?.setBackgroundColor?.('#F4F3EF');

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </React.StrictMode>
);
