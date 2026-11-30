import { cpSync, createReadStream, existsSync, statSync } from 'node:fs'
import { basename, join, normalize, resolve, sep } from 'node:path'
import react from '@vitejs/plugin-react'
import { defineConfig, type Plugin } from 'vite'

const dataDir = resolve(import.meta.dirname, '../data')

// Skraparens JSON ligger utanför web/: servera den på /data i dev och kopiera in den vid build.
function scraperData(): Plugin {
  return {
    name: 'scraper-data',
    configureServer(server) {
      server.middlewares.use('/data', (req, res, next) => {
        const path = decodeURIComponent((req.url ?? '').split('?')[0])
        const file = join(dataDir, normalize(path))
        if (!file.startsWith(dataDir + sep) || !existsSync(file) || !statSync(file).isFile()) {
          return next()
        }
        res.setHeader('Content-Type', 'application/json; charset=utf-8')
        createReadStream(file).pipe(res)
      })
    },
    closeBundle() {
      if (!existsSync(dataDir)) return
      cpSync(dataDir, resolve(import.meta.dirname, 'dist/data'), {
        recursive: true,
        filter: (source) => basename(source) !== '.git',
      })
    },
  }
}

export default defineConfig({
  // Relativa sökvägar så att sajten fungerar under /<repo>/ på GitHub Pages
  base: './',
  plugins: [react(), scraperData()],
})
