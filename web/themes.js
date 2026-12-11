/* Temas por marca — cores e tipografia extraídas dos manuais de marca.
 *
 * Cada marca tem:
 *   nome, logo (PNG recortado do manual, variante clara/escura, altura no cabeçalho),
 *   arte (pattern/grafismo do manual usado como fundo suave do cabeçalho),
 *   fontes (título/corpo — equivalentes Google Fonts das fontes do manual),
 *   paleta (cores institucionais do manual, usadas na faixa decorativa),
 *   light / dark: tokens de interface + cores de série dos gráficos.
 *
 * s1/s2 = cores das séries "TM por TC" e "TM por cupom". São os matizes do manual
 * com a luminosidade ajustada para passar no validador de paleta (banda de
 * luminosidade, croma mínimo, separação para daltonismo e contraste >= 3:1).
 */
window.BRAND_THEMES = {
  IMPETTUS: {
    nome: 'Grupo Impettus', sub: 'Todas as marcas',
    logo: { light: 'assets/impettus_logo_light.png', dark: 'assets/impettus_logo_dark.png', altura: 34 },
    arte: { src: 'assets/impettus_arte.png', light: { opacity: .4 }, dark: { opacity: .3 } },
    fontes: { titulo: '"Jost", "Century Gothic", sans-serif', corpo: '"Montserrat", "Gotham", sans-serif' },
    paleta: ['#1d1d1b', '#868686', '#db702d', '#f6cd46', '#0071bc'],
    light: { accent: '#db702d', accent2: '#0071bc', s1: '#db702d', s2: '#0071bc',
             bg: '#f4f3f0', card: '#ffffff', ink: '#1d1d1b', ink2: '#52514e', muted: '#868686',
             line: '#e3e1dc', grid: '#ecebe7', head: '#1d1d1b', chip: '#fbe8da' },
    dark:  { accent: '#e8894f', accent2: '#3f9be0', s1: '#ce641d', s2: '#2e8bd8',
             bg: '#141413', card: '#1d1d1b', ink: '#f0efec', ink2: '#c3c2b7', muted: '#8d8c86',
             line: '#2d2d2b', grid: '#272725', head: '#f0efec', chip: '#3a2416' },
  },
  BENDITO: {
    nome: 'Momento Bendito', sub: 'Cafés & doces',
    logo: { light: 'assets/bendito_logo_light.png', dark: 'assets/bendito_logo_dark.png', altura: 40 },
    arte: { src: 'assets/bendito_arte.png', light: { opacity: .14, filter: 'brightness(.25)' }, dark: { opacity: .3 } },
    fontes: { titulo: '"Fredoka", "Appetite", sans-serif', corpo: '"Outfit", sans-serif' },
    paleta: ['#63140c', '#c9d862', '#ab1659', '#37b49d', '#ffde08'],
    light: { accent: '#ab1659', accent2: '#37b49d', s1: '#ab1659', s2: '#2a9a86',
             bg: '#f8f3ec', card: '#ffffff', ink: '#2b1410', ink2: '#5e4a45', muted: '#8c7a76',
             line: '#e8ded4', grid: '#efe8df', head: '#63140c', chip: '#f6dfe9' },
    dark:  { accent: '#d9497f', accent2: '#37b49d', s1: '#c1316b', s2: '#089c86',
             bg: '#140b09', card: '#1b100e', ink: '#f6ede6', ink2: '#cdbcb3', muted: '#8f7f78',
             line: '#2f2320', grid: '#271c19', head: '#c9d862', chip: '#3d1a2b' },
  },
  BUTECO: {
    nome: 'Buteco Seu Rufino', sub: 'Boteco raiz',
    logo: { light: 'assets/buteco_logo_light.png', dark: 'assets/buteco_logo_dark.png', altura: 52 },
    arte: { src: 'assets/buteco_arte.png', light: { opacity: .18 }, dark: { opacity: .28 } },
    fontes: { titulo: '"Bree Serif", "Stroma", serif', corpo: '"Nunito", "Arial Rounded MT", sans-serif' },
    paleta: ['#56271e', '#e9b412', '#183a68', '#9c2433', '#91acda'],
    light: { accent: '#183a68', accent2: '#e9b412', s1: '#4072b6', s2: '#a87f0d',
             bg: '#f5f1e8', card: '#ffffff', ink: '#1f1a14', ink2: '#564b3f', muted: '#8a7f73',
             line: '#e4ddd0', grid: '#ece6da', head: '#183a68', chip: '#dde6f4' },
    dark:  { accent: '#91acda', accent2: '#e9b412', s1: '#5587cd', s2: '#b58c15',
             bg: '#0d131c', card: '#121a26', ink: '#eef0f4', ink2: '#bcc4d1', muted: '#7f8a99',
             line: '#232e3e', grid: '#1b2533', head: '#e9b412', chip: '#1f3352' },
  },
  ESPETTO: {
    nome: 'Espetto Carioca', sub: 'Bar & espetos',
    logo: { light: 'assets/espetto_logo_light.png', dark: 'assets/espetto_logo_dark.png', altura: 40 },
    arte: { src: 'assets/espetto_arte.png', contain: true, light: { opacity: .28 }, dark: { opacity: .3 } },
    fontes: { titulo: '"Anton", "Gobold", sans-serif', corpo: '"Work Sans", "Basic Sans", sans-serif' },
    paleta: ['#ffef93', '#ffe52f', '#ffb400', '#f78400', '#df6100', '#773413'],
    light: { accent: '#df6100', accent2: '#773413', s1: '#df6100', s2: '#934d2e',
             bg: '#fbf6e6', card: '#ffffff', ink: '#2a1a10', ink2: '#5c4634', muted: '#8f7a68',
             line: '#ece3cc', grid: '#f1ead7', head: '#773413', chip: '#ffe9c7' },
    dark:  { accent: '#f78400', accent2: '#ffb400', s1: '#a84803', s2: '#c28912',
             bg: '#15100d', card: '#1c1512', ink: '#f8f1e4', ink2: '#d4c6b4', muted: '#95877a',
             line: '#30261f', grid: '#271f1a', head: '#ffe52f', chip: '#4a2a10' },
  },
  MANE: {
    nome: 'Mané', sub: 'Um boteco f*#@',
    logo: { light: 'assets/mane_logo.png', dark: 'assets/mane_logo.png', altura: 42 },
    arte: { src: 'assets/mane_arte.png', light: { opacity: .11 }, dark: { opacity: .16 } },
    // Manual: Blowbrush (pincel). A pedido do marketing, no dashboard a Mané usa uma tipografia
    // mais formal, a mesma do Espetto: Anton (títulos) + Work Sans (texto).
    fontes: { titulo: '"Anton", "Oswald", sans-serif', corpo: '"Work Sans", sans-serif' },
    paleta: ['#da0e15', '#fddf45', '#0a4021', '#3d3d3b', '#1e1e1c'],
    light: { accent: '#da0e15', accent2: '#0a4021', s1: '#da0e15', s2: '#1f7a46',
             bg: '#f4f2ef', card: '#ffffff', ink: '#1e1e1c', ink2: '#4f4f4c', muted: '#848480',
             line: '#e2e0dc', grid: '#eae8e4', head: '#da0e15', chip: '#fde0e1' },
    dark:  { accent: '#f04a50', accent2: '#fddf45', s1: '#d90c14', s2: '#1e7a45',
             bg: '#141413', card: '#1e1e1c', ink: '#f2f1ee', ink2: '#c7c6c1', muted: '#8a8a86',
             line: '#30302e', grid: '#282826', head: '#fddf45', chip: '#4a1214' },
  },
  SIRENE: {
    nome: 'Sirène', sub: 'Bis!',
    logo: { light: 'assets/sirene_logo.png', dark: 'assets/sirene_logo.png', altura: 56 },
    arte: { src: 'assets/sirene_simbolo.png', contain: true, light: { opacity: .22 }, dark: { opacity: .2 } },
    fontes: { titulo: '"Arvo", "Clarendon BT", serif', corpo: '"Poppins", sans-serif' },
    paleta: ['#edb400', '#000000', '#151f6d', '#b51918', '#f18a00', '#ea5554', '#3186a9'],
    light: { accent: '#151f6d', accent2: '#edb400', s1: '#465caf', s2: '#a87f0d',
             bg: '#f3f3f6', card: '#ffffff', ink: '#101226', ink2: '#4b4d63', muted: '#80829a',
             line: '#e0e0e8', grid: '#e9e9ef', head: '#151f6d', chip: '#e2e5f7' },
    dark:  { accent: '#8c9bea', accent2: '#edb400', s1: '#536bbf', s2: '#b78b06',
             bg: '#0c0e1e', card: '#12142a', ink: '#eeeef5', ink2: '#bfc0d2', muted: '#8183a0',
             line: '#232643', grid: '#1b1e37', head: '#edb400', chip: '#1f2554' },
  },
};

/* Cores de série por marca nos gráficos comparativos (ordem fixa, validada
 * para pares adjacentes em claro e escuro). A cor segue a marca, nunca a posição. */
window.BRAND_SERIES_ORDER = ['MANE', 'BUTECO', 'ESPETTO', 'SIRENE', 'BENDITO'];
window.BRAND_SERIES = {
  MANE:    { light: '#da0e15', dark: '#d90c14' },
  BUTECO:  { light: '#4072b6', dark: '#5587cd' },
  ESPETTO: { light: '#df6100', dark: '#c66b0e' },
  SIRENE:  { light: '#465caf', dark: '#536bbf' },
  BENDITO: { light: '#ab1659', dark: '#c1316b' },
};

/* Paleta categórica de 8 posições (referência validada) — usada quando as séries
 * são lojas, que não têm cor própria. */
window.STORE_SERIES = {
  light: ['#2a78d6', '#eb6834', '#1baf7a', '#eda100', '#e87ba4', '#008300', '#6250d6', '#e34948'],
  dark:  ['#3987e5', '#d95926', '#199e70', '#c98500', '#d55181', '#0ca30c', '#9085e9', '#e66767'],
};

/* Status (fixo, nunca segue a marca): usado só nos deltas, sempre com ícone + texto. */
window.STATUS = {
  light: { good: '#0a7a0a', bad: '#c23030' },
  dark:  { good: '#3fbf3f', bad: '#f06b6b' },
};
