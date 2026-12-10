// Vite writes index.html into public/frontend; Frappe serves the page from www/lens.html.
import fs from 'fs'
fs.copyFileSync('../lens_builder/public/frontend/index.html', '../lens_builder/www/lens.html')
