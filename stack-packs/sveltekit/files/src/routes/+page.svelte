<script lang="ts">
	let count = $state(0);
</script>

<main>
	<h1>Get started</h1>
	<p>Edit <code>src/routes/+page.svelte</code> and save to see the change.</p>
	<button type="button" onclick={() => (count += 1)}>Count is {count}</button>
</main>
