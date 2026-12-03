// CSS do Mantine PRIMEIRO: o App.css vem depois e continua valendo onde
// redefine algo (cabecalho, abas, filtros que ainda nao migraram).
import '@mantine/core/styles.css'
import React from 'react'
import ReactDOM from 'react-dom/client'
import { MantineProvider, createTheme } from '@mantine/core'
import App from './App.jsx'
import './App.css'

// Fonte do sistema (antes o app caia no Times New Roman do navegador) e
// violeta como cor principal, combinando com o degrade do cabecalho.
const FONTE_SISTEMA =
  "system-ui, -apple-system, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif"

const tema = createTheme({
  primaryColor: 'violet',
  defaultRadius: 'md',
  fontFamily: FONTE_SISTEMA,
  headings: { fontFamily: FONTE_SISTEMA },
})

// Este é o ponto de entrada da aplicação React
ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <MantineProvider theme={tema} defaultColorScheme="light">
      <App />
    </MantineProvider>
  </React.StrictMode>,
)
