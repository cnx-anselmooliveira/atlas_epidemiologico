// Registro único das seções do site: a página inicial (cartões) e o cabeçalho (navegação)
// leem esta lista, então os dois nunca divergem. Seção nova = entrada aqui + página em src/pages.

export type StatusSecao = 'disponivel' | 'em-breve';

/** Ícones de public/icons.svg (#i-<nome>). */
export type Icone = 'chart' | 'map' | 'info' | 'pulse' | 'database' | 'calendar' | 'alert' | 'table';

/** Seções principais e o grupo "Análises" (no cabeçalho, um menu próprio). */
export type GrupoSecao = 'principal' | 'analises';

export interface Secao {
	id: string;
	titulo: string;
	descricao: string;
	/** Caminho da página; seções "em breve" não têm link. */
	href: string;
	status: StatusSecao;
	icone: Icone;
	grupo?: GrupoSecao;
	/** A página lê ?pais=: os links para ela mantêm o país escolhido. */
	porPais?: boolean;
}

export const SECOES: readonly Secao[] = [
	{
		id: 'serie-historica',
		titulo: 'Série histórica',
		descricao: 'Casos prováveis de dengue por semana epidemiológica, desde 2000, no Brasil e em cada UF.',
		href: '/serie-historica',
		status: 'disponivel',
		icone: 'chart',
		porPais: true,
	},
	{
		id: 'mapa',
		titulo: 'Mapa por UF',
		descricao: 'Incidência por 100 mil habitantes em cada UF no ano escolhido, com o ranking dos estados.',
		href: '/mapa',
		status: 'disponivel',
		icone: 'map',
		porPais: true,
	},
	{
		id: 'previsao',
		titulo: 'Previsão',
		descricao: 'Casos esperados nas próximas semanas segundo os modelos de previsão do Atlas.',
		href: '/previsao',
		status: 'disponivel',
		icone: 'pulse',
		porPais: true,
	},
	{
		id: 'qualidade-dos-dados',
		titulo: 'Qualidade dos dados',
		descricao: 'Classificação final das notificações e preenchimento da data dos sintomas e da UF de residência no SINAN.',
		href: '/qualidade-dos-dados',
		status: 'disponivel',
		icone: 'database',
		porPais: true,
	},
	{
		id: 'sazonalidade',
		titulo: 'Sazonalidade',
		descricao: 'Quando a dengue chega a cada região: mapa de calor por semana e as temporadas lado a lado.',
		href: '/sazonalidade',
		status: 'disponivel',
		icone: 'calendar',
		grupo: 'analises',
		porPais: true,
	},
	{
		id: 'canal-endemico',
		titulo: 'Canal endêmico',
		descricao: 'Se a semana está dentro, acima ou abaixo do esperado para a época do ano, e as regiões em alerta.',
		href: '/canal-endemico',
		status: 'disponivel',
		icone: 'alert',
		grupo: 'analises',
		porPais: true,
	},
	{
		id: 'gravidade',
		titulo: 'Gravidade e perfil',
		descricao: 'Da notificação ao óbito, a letalidade por região e a pirâmide etária dos casos.',
		href: '/gravidade',
		status: 'disponivel',
		icone: 'table',
		grupo: 'analises',
		porPais: true,
	},
	{
		id: 'evolucao',
		titulo: 'Evolução',
		descricao: 'O mapa semana a semana, com reprodução, e a corrida do ranking das regiões ano a ano.',
		href: '/evolucao',
		status: 'disponivel',
		icone: 'map',
		grupo: 'analises',
		porPais: true,
	},
	{
		id: 'sobre',
		titulo: 'Sobre',
		descricao: 'Fontes de dados, definições dos indicadores e data da última atualização.',
		href: '/sobre',
		status: 'disponivel',
		icone: 'info',
	},
];

export const SECOES_PRINCIPAIS = SECOES.filter((s) => (s.grupo ?? 'principal') === 'principal');
export const SECOES_ANALISES = SECOES.filter((s) => s.grupo === 'analises');

/** Link da seção mantendo o país da página atual (?pais=) quando a seção é por país. */
export function hrefDaSecao(secao: Secao, url: URL): string {
	const pais = url.searchParams.get('pais');
	return secao.porPais && pais ? `${secao.href}?pais=${encodeURIComponent(pais)}` : secao.href;
}

export function secaoAtual(caminho: string): Secao | undefined {
	return SECOES.find((s) => caminho === s.href || caminho.startsWith(`${s.href}/`));
}
