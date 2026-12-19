import { CheckIcon } from './ArrowIcon';

const ChartMock = () => (
	<div className='lp-chart-mock' aria-hidden='true'>
		<div className='lp-cm'>
			<span className='lp-cm-t'>Vitals</span>
			<div className='lp-cm-g'>
				<i />
				<i />
				<i />
				<i />
				<i />
				<i />
			</div>
		</div>
		<div className='lp-cm'>
			<span className='lp-cm-t'>Medications</span>
			<div className='lp-cm-rows'>
				<i style={{ width: '90%' }} />
				<i style={{ width: '80%' }} />
				<i style={{ width: '85%' }} />
				<i style={{ width: '70%' }} />
			</div>
		</div>
		<div className='lp-cm'>
			<span className='lp-cm-t'>Lab results</span>
			<div className='lp-cm-rows'>
				<i style={{ width: '95%' }} />
				<i style={{ width: '88%' }} />
				<i style={{ width: '92%' }} />
			</div>
		</div>
		<div className='lp-cm'>
			<span className='lp-cm-t'>Diagnoses</span>
			<div className='lp-cm-rows'>
				<i style={{ width: '80%' }} />
				<i style={{ width: '75%' }} />
				<i style={{ width: '82%' }} />
			</div>
		</div>
		<div className='lp-cm'>
			<span className='lp-cm-t'>Clinical notes</span>
			<div className='lp-cm-rows'>
				<i style={{ width: '100%' }} />
				<i style={{ width: '92%' }} />
				<i style={{ width: '96%' }} />
				<i style={{ width: '60%' }} />
			</div>
		</div>
		<div className='lp-cm'>
			<span className='lp-cm-t'>Visit history</span>
			<div className='lp-cm-rows'>
				<i style={{ width: '90%' }} />
				<i style={{ width: '85%' }} />
				<i style={{ width: '88%' }} />
				<i style={{ width: '70%' }} />
			</div>
		</div>
	</div>
);

type Row = {
	eyebrow: string;
	title: string;
	body: React.ReactNode;
	points: string[];
	visual: React.ReactNode;
	alt?: boolean;
};

const ROWS: Row[] = [
	{
		eyebrow: 'The chart',
		title: 'The whole record, on one screen.',
		body: (
			<>
				Vitals, medications, clinical notes, labs, diagnoses and visit history
				sit together, no tab-hopping, no digging. An allergy banner stays pinned
				so it&rsquo;s never missed.
			</>
		),
		points: [
			'Six record sections in a single scannable grid',
			'Add a note, lab, med or diagnosis inline during a visit',
			'Printable visit report for every encounter',
		],
		visual: <ChartMock />,
	},
];

export const FeatureRows = () => (
	<>
		{ROWS.map((row) => (
			<section
				key={row.eyebrow}
				className={`lp-feat${row.alt ? ' lp-feat--alt' : ''}`}
			>
				<div className='lp-feat-grid'>
					<div className='lp-feat-copy'>
						<span className='lp-eyebrow'>{row.eyebrow}</span>
						<h2>{row.title}</h2>
						<p>{row.body}</p>
						<ul className='lp-pts'>
							{row.points.map((p) => (
								<li key={p}>
									<CheckIcon />
									{p}
								</li>
							))}
						</ul>
					</div>
					<div className='lp-feat-visual'>{row.visual}</div>
				</div>
			</section>
		))}
	</>
);
