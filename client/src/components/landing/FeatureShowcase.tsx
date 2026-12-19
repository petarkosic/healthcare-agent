import {
	useEffect,
	useRef,
	useState,
	type CSSProperties,
	type ReactNode,
} from 'react';
import { CheckIcon } from './ArrowIcon';

const STAGE_MS = 7000;

const SparkleIcon = () => (
	<svg viewBox='0 0 24 24' fill='none' aria-hidden='true'>
		<path
			d='M12 3l1.8 4.9L19 9.7l-4.9 1.8L12 16l-1.8-4.5L5 9.7l5.2-1.8L12 3Z'
			stroke='currentColor'
			strokeWidth='1.5'
			strokeLinejoin='round'
		/>
	</svg>
);

const OverviewMock = () => (
	<div className='lp-ai' aria-hidden='true'>
		<div className='lp-ai-h'>
			<SparkleIcon />
			AI Assistant
		</div>
		<div className='lp-ai-b'>
			<p className='lp-ai-ov'>
				47-year-old with essential hypertension, hyperlipidemia and type&nbsp;2
				diabetes. Last visit was a medication review; BP and lipids at target.
				Recent labs show potassium above range and HbA1c above the plan&rsquo;s
				goal.
			</p>
			<div className='lp-ai-crit'>
				<h4>Critical findings</h4>
				<ul>
					<li>
						Serum potassium 5.3&nbsp;mmol/L &mdash; above range; review ACE
						inhibitor dosing.
					</li>
					<li>
						HbA1c 6.4% &mdash; above target for this patient&rsquo;s plan.
					</li>
				</ul>
			</div>
			<ul className='lp-ai-q'>
				<li>Are you taking the ramipril every day, and any side effects?</li>
				<li>
					Any new leg swelling, breathlessness, or dizziness since the last
					visit?
				</li>
			</ul>
		</div>
		<div className='lp-ai-foot'>
			<div className='lp-ai-seg'>Recommendations</div>
			<div className='lp-ai-seg'>Medications</div>
		</div>
	</div>
);

const RECS = [
	{
		level: 'high',
		label: 'High',
		text: 'Repeat potassium and creatinine within one week',
		reason: 'Potassium above range while on an ACE inhibitor',
		followUp: true,
	},
	{
		level: 'med',
		label: 'Medium',
		text: 'Review the home blood pressure log at the next visit',
		reason: 'Readings improved but are not yet consistently at target',
		followUp: false,
	},
	{
		level: 'low',
		label: 'Low',
		text: 'Reinforce diet and activity counselling',
		reason: 'HbA1c still above the plan’s goal',
		followUp: false,
	},
];

const RecommendationsMock = () => (
	<div className='lp-med-mock' aria-hidden='true'>
		<div className='lp-med-t'>Recommendations</div>
		{RECS.map((rec) => (
			<div className='lp-mm' key={rec.text}>
				<div className='lp-mm-top'>
					<span className={`lp-mm-act lp-mm-act--${rec.level}`}>
						{rec.label}
					</span>
					<span className='lp-mm-nm'>{rec.text}</span>
				</div>
				<div className='lp-mm-rsn'>Reason: {rec.reason}</div>
				{rec.followUp && (
					<span className='lp-rec-follow'>Schedule follow-up &rarr;</span>
				)}
			</div>
		))}
	</div>
);

const MedicationsMock = () => (
	<div className='lp-med-mock' aria-hidden='true'>
		<div className='lp-med-t'>Suggested changes</div>
		<div className='lp-mm'>
			<div className='lp-mm-top'>
				<span className='lp-mm-act lp-mm-act--inc'>Increase</span>
				<span className='lp-mm-nm'>Lisinopril</span>
			</div>
			<div className='lp-mm-dose'>20 mg &middot; once daily</div>
			<div className='lp-mm-rsn'>
				Reason: elevated blood pressure at last two visits
			</div>
		</div>
		<div className='lp-mm'>
			<div className='lp-mm-top'>
				<span className='lp-mm-act lp-mm-act--add'>Add</span>
				<span className='lp-mm-nm'>Metformin</span>
			</div>
			<div className='lp-mm-dose'>500 mg &middot; twice daily</div>
			<div className='lp-mm-rsn'>
				Reason: HbA1c above target; first-line for type 2 diabetes
			</div>
		</div>
		<div className='lp-mm'>
			<div className='lp-mm-top'>
				<span className='lp-mm-act lp-mm-act--add'>Add</span>
				<span className='lp-mm-nm'>Empagliflozin</span>
			</div>
			<div className='lp-mm-dose'>10 mg &middot; once daily</div>
			<div className='lp-mm-rsn'>
				Reason: glycemic control with cardiovascular benefit
			</div>
		</div>
	</div>
);

const ChatMock = () => (
	<div className='lp-ai' aria-hidden='true'>
		<div className='lp-ai-h'>
			<SparkleIcon />
			Chat
		</div>
		<div className='lp-chat-b'>
			<div className='lp-chat-u'>
				How has blood pressure trended over the last six months?
			</div>
			<div className='lp-chat-a'>
				Systolic pressure fell from 152 to 128&nbsp;mmHg across five readings
				and is now within the target range.
				<svg viewBox='0 0 200 56' preserveAspectRatio='none'>
					<polyline points='4,8 54,16 104,28 150,36 196,46' />
					<circle cx='4' cy='8' r='3' />
					<circle cx='54' cy='16' r='3' />
					<circle cx='104' cy='28' r='3' />
					<circle cx='150' cy='36' r='3' />
					<circle cx='196' cy='46' r='3' />
				</svg>
				<span className='lp-chat-src'>Source: vitals, 5 readings</span>
			</div>
		</div>
		<div className='lp-chat-in'>Ask about this patient&hellip;</div>
	</div>
);

type Stage = {
	id: string;
	label: string;
	eyebrow: string;
	title: string;
	body: ReactNode;
	points: string[];
	visual: ReactNode;
};

const STAGES: Stage[] = [
	{
		id: 'overview',
		label: 'Overview',
		eyebrow: 'AI patient brief',
		title: 'A read on the patient, the moment you need one.',
		body: (
			<>
				Open the assistant during the visit for a plain-language take on where
				the patient stands: active problems, recent labs, and what can&rsquo;t
				wait. Chart something new and the next read reflects it.
			</>
		),
		points: [
			'Critical findings pulled to the top: out-of-range labs, interactions',
			'Suggested questions worth asking this patient',
			"Grounded in the patient's own history, not generic advice",
		],
		visual: <OverviewMock />,
	},
	{
		id: 'recommendations',
		label: 'Recommendations',
		eyebrow: 'Next steps',
		title: 'Follow-ups and next steps, each with its reason.',
		body: (
			<>
				Ask for recommendations and get a short, prioritized list. Every
				suggestion is checked against the patient&rsquo;s allergies and current
				medications, and a suggested follow-up can go straight onto your Google
				Calendar.
			</>
		),
		points: [
			'High, medium and low priority, each with a stated reason',
			'One click from a suggested follow-up to a scheduled visit',
			'Validated against a schema before it reaches you',
		],
		visual: <RecommendationsMock />,
	},
	{
		id: 'medications',
		label: 'Medications',
		eyebrow: 'Guardrailed suggestions',
		title: 'Medication ideas with real numbers and a safety net.',
		body: (
			<>
				When the assistant proposes a change it gives a concrete dose and
				frequency, matched to the patient&rsquo;s conditions and current meds.
				Every AI response is validated against a schema and a guardrail check
				before it reaches you.
			</>
		),
		points: [
			'Add / increase / continue / stop - each with a stated reason',
			'Prompt-injection defenses on all patient-derived text',
			'Traced end-to-end so every generation is auditable',
		],
		visual: <MedicationsMock />,
	},
	{
		id: 'chat',
		label: 'Chat',
		eyebrow: 'Patient chat',
		title: 'Ask the chart a question, get an answer you can check.',
		body: (
			<>
				Talk to one patient&rsquo;s record in plain language. The assistant
				looks at patient data, then answers from what it found, with trend
				charts drawn inline.
			</>
		),
		points: [
			"Scoped to a single patient's chart, never other patients",
			'Searches the full note history, not just the latest note',
			'Limits on tool use, and notes are treated as data, not instructions',
		],
		visual: <ChatMock />,
	},
];

export const FeatureShowcase = () => {
	const [stage, setStage] = useState(0);
	const [paused, setPaused] = useState(false);
	// Bumped on a manual click so the progress bar restarts even on the same stage.
	const [cycle, setCycle] = useState(0);
	// Time left in the current stage, so a hover pause resumes where it stopped.
	const remaining = useRef(STAGE_MS);
	const startedAt = useRef(0);

	// Declared before the timer effect: on a stage change the timer's cleanup runs
	// first, then this resets the budget, then the timer starts with a full stage.
	useEffect(() => {
		remaining.current = STAGE_MS;
	}, [stage, cycle]);

	useEffect(() => {
		const reduced = window.matchMedia(
			'(prefers-reduced-motion: reduce)',
		).matches;
		if (paused || reduced) return;

		startedAt.current = Date.now();
		const id = window.setTimeout(
			() => setStage((s) => (s + 1) % STAGES.length),
			remaining.current,
		);

		return () => {
			window.clearTimeout(id);
			remaining.current = Math.max(
				0,
				remaining.current - (Date.now() - startedAt.current),
			);
		};
	}, [stage, paused, cycle]);

	return (
		<section
			className='lp-feat lp-show'
			id='features'
			onMouseEnter={() => setPaused(true)}
			onMouseLeave={() => setPaused(false)}
			onFocus={() => setPaused(true)}
			onBlur={() => setPaused(false)}
		>
			<div
				className='lp-show-tabs'
				role='tablist'
				aria-label='What the assistant does'
				data-paused={paused}
				style={{ '--stage-ms': `${STAGE_MS}ms` } as CSSProperties}
			>
				{STAGES.map((s, i) => {
					const state = i < stage ? 'done' : i === stage ? 'active' : 'todo';

					return (
						<button
							key={s.id}
							type='button'
							role='tab'
							id={`lp-tab-${s.id}`}
							aria-selected={i === stage}
							aria-controls={`lp-panel-${s.id}`}
							className='lp-show-tab'
							data-state={state}
							onClick={() => {
								setStage(i);
								setCycle((c) => c + 1);
							}}
						>
							<span className='lp-show-tab-label'>{s.label}</span>
							<span className='lp-show-bar' aria-hidden='true'>
								<i key={`${state}-${cycle}`} data-state={state} />
							</span>
						</button>
					);
				})}
			</div>

			<div className='lp-show-stages'>
				{STAGES.map((s, i) => (
					<div
						key={s.id}
						role='tabpanel'
						id={`lp-panel-${s.id}`}
						aria-labelledby={`lp-tab-${s.id}`}
						aria-hidden={i !== stage}
						data-active={i === stage}
						className='lp-feat-grid lp-show-stage'
					>
						<div className='lp-feat-copy'>
							<span className='lp-eyebrow'>{s.eyebrow}</span>
							<h2>{s.title}</h2>
							<p>{s.body}</p>
							<ul className='lp-pts'>
								{s.points.map((p) => (
									<li key={p}>
										<CheckIcon />
										{p}
									</li>
								))}
							</ul>
						</div>
						<div className='lp-feat-visual'>{s.visual}</div>
					</div>
				))}
			</div>
		</section>
	);
};
