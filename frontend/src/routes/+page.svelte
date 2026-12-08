<script>
	import { onMount, onDestroy } from 'svelte';

	let centerX = 0;
	let centerY = 0;

	let drawing_temperature = '';
	let contact_temperature = '';
	let contact_time = '';
	let drawing_force = '';
	let drawing_slowness = '';
	let drawing_height = '';
	let curing_temperature = '';
	let curing_intensity = '';
	let curing_time = '';
	let stretching_delay = '';

	const updateCenter = () => {
		centerX = window.innerWidth / 2;
		centerY = window.innerHeight / 2;
	};

	const sendDataToServer = async () => {
		const payload = {
			contact_temperature: Number(contact_temperature),
			drawing_temperature: Number(drawing_temperature),
			contact_time: Number(contact_time),
			drawing_force: Number(drawing_force),
			drawing_slowness: Number(drawing_slowness),
			drawing_height: Number(drawing_height),
			curing_temperature: Number(curing_temperature),
			curing_intensity: Number(curing_intensity),
			curing_time: Number(curing_time),
			stretching_delay: Number(stretching_delay),
			client_epoch_ms: Date.now()
		};

		try {
			const response = await fetch('/send_data', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify(payload)
			});

			const result = await response.json();
			console.log('Server Response:', result);
		} catch (error) {
			console.error('Error sending data:', error);
		}
	};

	let currentTemperature = '';
	let currentForce = '';
	let machineStatus = '';
	let targetParams = null;
	let phaseEnd = null;

	let pollInterval;

	const fetchStatus = async () => {
		try {
			const res = await fetch('/status');
			if (res.ok) {
				const data = await res.json();
				currentTemperature = data.current_temperature;
				currentForce = data.current_force;
				machineStatus = data.status;
				targetParams = data.target_params;
				phaseEnd =
					data.phase_remaining == null ? null : new Date(Date.now() + data.phase_remaining * 1000);
			}
		} catch (e) {
			console.error('Failed to fetch status:', e);
		}
	};

	const updateParam = async (param, value) => {
		try {
			const response = await fetch('/update_param', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ param, value: Number(value) }),
			});
			if (!response.ok) {
				const err = await response.json();
				console.error('Update failed:', err);
			} else {
				const res = await response.json();
				console.log('Parameter updated', res);
			}
		} catch (e) {
			console.error('Failed to update param:', e);
		}
	};

	const skipWaiting = async () => {
		try {
			await fetch('/skip_waiting', { method: 'POST' });
		} catch (e) {
			console.error('Failed to skip waiting:', e);
		}
	};

	let isRecording = false;

	const startRecording = async () => {
		try {
			const response = await fetch('/record/start', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({})
			});
			const result = await response.json();
			console.log('Start Recording:', result);
			isRecording = true;
		} catch (error) {
			console.error('Error starting recording:', error);
		}
	};

	const stopRecording = async () => {
		try {
			const response = await fetch('/record/stop', {
				method: 'POST'
			});
			const result = await response.json();
			console.log('Stop Recording:', result);
			isRecording = false;
		} catch (error) {
			console.error('Error stopping recording:', error);
		}
	};

	onMount(() => {
		updateCenter();
		window.addEventListener('resize', updateCenter);

		// Start polling
		fetchStatus();
		pollInterval = setInterval(fetchStatus, 200);

		return () => {
			window.removeEventListener('resize', updateCenter);
			clearInterval(pollInterval);
		};
	});
</script>

<main>
	<div class="status-panel">
		<p>Current Temperature: {currentTemperature} °C</p>
		<p>Current Force: {currentForce} N</p>
		<p>Status: {machineStatus}</p>
		{#if phaseEnd}
			<p>Ends at: {phaseEnd.toLocaleTimeString()}</p>
		{/if}
		{#if targetParams}
			<h3>Target Params</h3>
			<pre>{JSON.stringify(targetParams, null, 2)}</pre>
		{/if}
	</div>
	<form on:submit|preventDefault={sendDataToServer}>
		<label class="form-row">
			<span>Contact Temperature:</span>
			<span class="input-unit">
				<input type="number" bind:value={contact_temperature} />
				<span class="unit">°C</span>
				<button type="button" on:click={() => updateParam('contact_temperature', contact_temperature)}>-></button>
			</span>
		</label>
		<label class="form-row">
			<span>Drawing Temperature:</span>
			<span class="input-unit">
				<input type="number" bind:value={drawing_temperature} />
				<span class="unit">°C</span>
				<button type="button" on:click={() => updateParam('drawing_temperature', drawing_temperature)}>-></button>
			</span>
		</label>
		<label class="form-row">
			<span>Contact Time:</span>
			<span class="input-unit">
				<input type="number" min="0" bind:value={contact_time} />
				<span class="unit">s</span>
				<button type="button" on:click={() => updateParam('contact_time', contact_time)}>-></button>
			</span>
		</label>
		<label class="form-row">
			<span>Drawing Force:</span>
			<span class="input-unit">
				<input type="number" min="0" step="any" bind:value={drawing_force} />
				<span class="unit">N</span>
				<button type="button" on:click={() => updateParam('drawing_force', drawing_force)}>-></button>
			</span>
		</label>
		<label class="form-row">
			<span>Drawing Slowness:</span>
			<span class="input-unit">
				<input type="number" min="20" bind:value={drawing_slowness} />
				<span class="unit">us</span>
				<button type="button" on:click={() => updateParam('drawing_slowness', drawing_slowness)}>-></button>
			</span>
		</label>
		<label class="form-row">
			<span>Drawing Height:</span>
			<span class="input-unit">
				<input type="number" min="0" max="100" bind:value={drawing_height} />
				<span class="unit">mm</span>
				<button type="button" on:click={() => updateParam('drawing_height', drawing_height)}>-></button>
			</span>
		</label>
		<label class="form-row">
			<span>Curing Temperature:</span>
			<span class="input-unit">
				<input type="number" bind:value={curing_temperature} />
				<span class="unit">°C</span>
				<button type="button" on:click={() => updateParam('curing_temperature', curing_temperature)}>-></button>
			</span>
		</label>
		<label class="form-row">
			<span>Curing Intensity:</span>
			<span class="input-unit">
				<input type="number" min="0" max="100" bind:value={curing_intensity} />
				<span class="unit">%</span>
				<button type="button" on:click={() => updateParam('curing_intensity', curing_intensity)}>-></button>
			</span>
		</label>
		<label class="form-row">
			<span>Curing Time:</span>
			<span class="input-unit">
				<input type="number" min="0" bind:value={curing_time} />
				<span class="unit">s</span>
				<button type="button" on:click={() => updateParam('curing_time', curing_time)}>-></button>
			</span>
		</label>
		<label class="form-row">
			<span>Stretching Delay:</span>
			<span class="input-unit">
				<input type="number" min="0" bind:value={stretching_delay} />
				<span class="unit">s</span>
				<button type="button" on:click={() => updateParam('stretching_delay', stretching_delay)}>-></button>
			</span>
		</label>
		<!-- Move both buttons into a flex container -->
		<div class="button-row">
			<button type="submit">Send Data</button>
			<button
				type="button"
				on:click={skipWaiting}
				disabled={!targetParams}
				class:is-disabled={!targetParams}>Skip Waiting</button
			>
			<button
				type="button"
				on:click={startRecording}
				disabled={isRecording}
				class:is-disabled={isRecording}
			>
				Start Recording
			</button>
			<button
				type="button"
				on:click={stopRecording}
				disabled={!isRecording}
				class:is-disabled={!isRecording}
			>
				Stop Recording
			</button>
		</div>
	</form>
</main>

<style>
	.button-row {
		display: flex;
		justify-content: center;
		gap: 16px;
		margin-top: 10px;
		margin-top: 0px;
	}
	button {
		font-size: 16px;
		cursor: pointer;
		background: #f9f9f9;
		position: static;
		transform: none;
		transition: background 0.2s, color 0.2s;
		border-radius: 8px;
	}
	button:disabled,
	.is-disabled {
		background: #eee;
		color: #aaa;
		cursor: not-allowed;
	}
	form {
		display: flex;
		flex-direction: column;
		align-items: stretch;
		gap: 10px;
		margin-bottom: 10px;
		margin-top: 0px;
		padding: 20px;
		padding-top: 5px;
		max-width: 350px;
	}

	.form-row {
		display: flex;
		align-items: center;
		font-size: 16px;
		gap: 8px; /* Reduce gap between label and input-unit */
	}

	.form-row > span:first-child {
		flex: 0 1 auto; /* Don't force label to take all space */
		text-align: left;
		min-width: 120px; /* Optional: set a min-width for label for alignment */
		margin-right: 8px;
	}

	.input-unit {
		display: flex;
		align-items: center;
		gap: 4px;
		flex: 1 1 0;
		justify-content: flex-end;
		min-width: 0;
	}

	.input-unit input {
		font-size: 16px;
		flex: 1 1 0;
		min-width: 0;
		background: #f9f9f9;
		text-align: right;
		max-width: 100px; /*Optional: limit input width*/
	}

	.unit {
		margin-left: 2px;
		font-size: 16px;
		color: #555;
		white-space: nowrap;
	}
	label {
		font-size: 16px;
	}
	.status-panel {
		margin-top: 5px;
		margin-left: 20px;
		margin-right: 20px;
		margin-bottom: 5px;
		padding: 20px;
		padding-top: 5px;
		padding-bottom: 5px;
		border: 1px solid #ccc;
		border-radius: 8px;
		background: #f9f9f9;
		width: centerX;
		text-align: left;
		max-width: 310px;
	}
</style>
