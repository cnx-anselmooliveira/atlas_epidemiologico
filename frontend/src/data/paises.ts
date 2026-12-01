// Países da América do Sul no seletor do site. Só os que têm `dados` registrados (regiões, fonte,
// coluna de casos) podem ficar `disponivel`; os outros aparecem como "em breve".
//
// Para tornar um país disponível: dados publicados na API (/gold/{codigo}/...), a entrada `dados`
// aqui e o código dele em ATLAS_PAISES_DISPONIVEIS no ambiente (ver frontend/README.md). O Brasil
// está sempre disponível. A Argentina tem os dados registrados e é ligada por ambiente (dev e hml
// antes de prod), sem mudar o código: ATLAS_PAISES_DISPONIVEIS=br,ar.

import { PROVINCIAS_AR } from './provincias-ar';
import { UFS } from './ufs';

export type CodigoPais = 'ar' | 'bo' | 'br' | 'cl' | 'co' | 'ec' | 'gy' | 'pe' | 'py' | 'sr' | 'uy' | 've';

export interface Regiao {
	sigla: string;
	nome: string;
}

export interface DadosPais {
	/** Regiões do filtro e do mapa (código igual ao da coluna `uf` da API). */
	regioes: readonly Regiao[];
	/** Nome da região no singular, para rótulos ("UF", "Província"). */
	rotuloRegiao: string;
	/** Coluna de casos das golds do país e como chamá-la na página. */
	colunaCasos: 'probable_cases' | 'confirmed_cases';
	rotuloCasos: string;
	/** Fonte dos casos e da população, citada nas páginas. */
	fonte: string;
	/** Selo curto da fonte (ao lado da data de atualização). */
	selo: string;
	/** Linhas do rodapé: fonte dos casos, fonte da população e a definição de caso em uma frase. */
	rodape: readonly [string, string, string];
	/** Nota da série: o que é contado e por qual data. */
	notaSerie: string;
	/** A API tem previsões deste país (/forecast/*). */
	previsao: boolean;
	/** A fonte tem os campos da página Qualidade dos dados (classificação final, datas, lugar). */
	qualidade: boolean;
	/** Definição de caso: os números de países diferentes não são comparáveis. */
	aviso: string;
}

export interface Pais {
	codigo: CodigoPais;
	nome: string;
	/** SVG 4:3 em public/flags (flag-icons, MIT). */
	bandeira: string;
	disponivel: boolean;
	dados?: DadosPais;
}

export const PAIS_PADRAO: CodigoPais = 'br';

const BRASIL: DadosPais = {
	regioes: UFS.map((u) => ({ sigla: u.sigla, nome: u.nome })),
	rotuloRegiao: 'UF',
	colunaCasos: 'probable_cases',
	rotuloCasos: 'casos prováveis',
	fonte: 'SINAN/Ministério da Saúde e população do IBGE',
	selo: 'SINAN',
	rodape: ['SINAN · Ministério da Saúde', 'População: IBGE', 'Casos prováveis: notificações não descartadas.'],
	notaSerie: 'Fonte: SINAN/Ministério da Saúde. Casos prováveis = notificações não descartadas, pela semana de início dos sintomas.',
	previsao: true,
	qualidade: true,
	aviso:
		'No Brasil, casos prováveis: notificações que não foram descartadas (SINAN). Não compare diretamente com os números de outros países, que usam outras definições de caso.',
};

const ARGENTINA: DadosPais = {
	regioes: PROVINCIAS_AR,
	rotuloRegiao: 'Província',
	colunaCasos: 'confirmed_cases',
	rotuloCasos: 'casos confirmados',
	fonte: 'Ministerio de Salud de la Nación (datos.salud.gob.ar, CC BY 4.0) e população do INDEC',
	selo: 'SNVS',
	rodape: ['SNVS · Ministerio de Salud de la Nación', 'População: INDEC', 'Casos confirmados de dengue.'],
	notaSerie:
		'Fonte: Ministerio de Salud de la Nación (datos.salud.gob.ar, CC BY 4.0). Casos confirmados de dengue, pela semana epidemiológica publicada na fonte.',
	previsao: false,
	qualidade: false,
	aviso:
		'Na Argentina, casos confirmados de dengue do Sistema Nacional de Vigilancia de la Salud, por província de residência. Não compare diretamente com os casos prováveis do Brasil.',
};

/** Códigos ligados no ambiente (servidor): ATLAS_PAISES_DISPONIVEIS="br,ar". Sem a variável, só o Brasil. */
function ligados(): Set<string> {
	const bruto = (typeof process !== 'undefined' && process.env?.ATLAS_PAISES_DISPONIVEIS) || '';
	return new Set([PAIS_PADRAO, ...bruto.split(',').map((c) => c.trim().toLowerCase())]);
}
const LIGADOS = ligados();

// só fica disponível quem tem dados registrados e está ligado no ambiente
const p = (codigo: CodigoPais, nome: string, dados?: DadosPais): Pais => ({
	codigo,
	nome,
	bandeira: `/flags/${codigo}.svg`,
	disponivel: dados !== undefined && LIGADOS.has(codigo),
	dados,
});

// Disponíveis primeiro; no celular a fileira rola só dentro do seletor.
export const PAISES: readonly Pais[] = [
	p('br', 'Brasil', BRASIL),
	p('ar', 'Argentina', ARGENTINA),
	p('bo', 'Bolívia'),
	p('cl', 'Chile'),
	p('co', 'Colômbia'),
	p('ec', 'Equador'),
	p('gy', 'Guiana'),
	p('py', 'Paraguai'),
	p('pe', 'Peru'),
	p('sr', 'Suriname'),
	p('uy', 'Uruguai'),
	p('ve', 'Venezuela'),
];

const PorCodigo = new Map(PAISES.map((x) => [x.codigo, x]));

export function paisPorCodigo(codigo: string | null | undefined): Pais | undefined {
	return codigo ? PorCodigo.get(codigo.toLowerCase() as CodigoPais) : undefined;
}

/** O país pedido na URL (`?pais=`), se disponível; senão o padrão (Brasil). */
export function paisDaUrl(url: URL): Pais & { dados: DadosPais } {
	const pedido = paisPorCodigo(url.searchParams.get('pais'));
	const pais = pedido?.disponivel && pedido.dados ? pedido : PorCodigo.get(PAIS_PADRAO)!;
	return pais as Pais & { dados: DadosPais };
}

/** Link de uma página por país mantendo o país (o padrão não vai na URL). */
export function comPais(pais: Pais, caminho: string, params: Record<string, string | number | undefined> = {}): string {
	const q = new URLSearchParams();
	for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== '') q.set(k, String(v));
	if (pais.codigo !== PAIS_PADRAO) q.set('pais', pais.codigo);
	const s = q.toString();
	return s ? `${caminho}?${s}` : caminho;
}

export function nomeDaRegiao(pais: Pais, sigla: string): string {
	return pais.dados?.regioes.find((r) => r.sigla === sigla)?.nome ?? sigla;
}
