// As 24 jurisdições da Argentina: código ISO 3166-2:AR sem o prefixo "AR-" (como na gold e na
// geometria da API) e nome. Mesma lista do seed seed_provincia_argentina do dbt.

export interface Provincia {
	sigla: string;
	nome: string;
}

export const PROVINCIAS_AR: readonly Provincia[] = [
	{ sigla: 'B', nome: 'Buenos Aires' },
	{ sigla: 'K', nome: 'Catamarca' },
	{ sigla: 'H', nome: 'Chaco' },
	{ sigla: 'U', nome: 'Chubut' },
	{ sigla: 'C', nome: 'Ciudad Autónoma de Buenos Aires' },
	{ sigla: 'X', nome: 'Córdoba' },
	{ sigla: 'W', nome: 'Corrientes' },
	{ sigla: 'E', nome: 'Entre Ríos' },
	{ sigla: 'P', nome: 'Formosa' },
	{ sigla: 'Y', nome: 'Jujuy' },
	{ sigla: 'L', nome: 'La Pampa' },
	{ sigla: 'F', nome: 'La Rioja' },
	{ sigla: 'M', nome: 'Mendoza' },
	{ sigla: 'N', nome: 'Misiones' },
	{ sigla: 'Q', nome: 'Neuquén' },
	{ sigla: 'R', nome: 'Río Negro' },
	{ sigla: 'A', nome: 'Salta' },
	{ sigla: 'J', nome: 'San Juan' },
	{ sigla: 'D', nome: 'San Luis' },
	{ sigla: 'Z', nome: 'Santa Cruz' },
	{ sigla: 'S', nome: 'Santa Fe' },
	{ sigla: 'G', nome: 'Santiago del Estero' },
	{ sigla: 'V', nome: 'Tierra del Fuego' },
	{ sigla: 'T', nome: 'Tucumán' },
];
