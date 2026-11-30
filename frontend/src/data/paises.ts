// Países da América do Sul no seletor do site. Só os que têm `dados` registrados (regiões, fonte,
// coluna de casos) podem ficar `disponivel`; os outros aparecem como "em breve".
//
// Para tornar um país disponível: dados publicados na API (/gold/{codigo}/...), a entrada `dados`
// aqui e `disponivel: true` (ver frontend/README.md). A Argentina tem os dados registrados e fica
// indisponível até a integração em hml (tarefa 7.1 da mudança add-argentina-country).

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
	aviso:
		'No Brasil, casos prováveis: notificações que não foram descartadas (SINAN). Não compare diretamente com os números de outros países, que usam outras definições de caso.',
};

const ARGENTINA: DadosPais = {
	regioes: PROVINCIAS_AR,
	rotuloRegiao: 'Província',
	colunaCasos: 'confirmed_cases',
	rotuloCasos: 'casos confirmados',
	fonte: 'Ministerio de Salud de la Nación (datos.salud.gob.ar, CC BY 4.0) e população do INDEC',
	aviso:
		'Na Argentina, casos confirmados de dengue do Sistema Nacional de Vigilancia de la Salud, por província de residência. Não compare diretamente com os casos prováveis do Brasil.',
};

const p = (codigo: CodigoPais, nome: string, disponivel = false, dados?: DadosPais): Pais => ({
	codigo,
	nome,
	bandeira: `/flags/${codigo}.svg`,
	disponivel,
	dados,
});

// Disponíveis primeiro; no celular a fileira rola só dentro do seletor.
export const PAISES: readonly Pais[] = [
	p('br', 'Brasil', true, BRASIL),
	p('ar', 'Argentina', false, ARGENTINA),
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

export function nomeDaRegiao(pais: Pais, sigla: string): string {
	return pais.dados?.regioes.find((r) => r.sigla === sigla)?.nome ?? sigla;
}
