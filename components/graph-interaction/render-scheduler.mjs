// Original KPA adaptation of SciPlotStudio app.js 991-1053 (MIT architecture reference).
// Preview scheduling only: never schedule presentation edits or scientific calculations here.
export function createRenderScheduler(render) {
  if (typeof render !== 'function') throw new TypeError('Renderer required');
  const graphs = new Map(), queue = new Map();
  let active = null, sequence = 0;
  const finish = (job, status, extra = {}) => job.resolve({status, ticket:job.ticket, ...extra});
  const current = ticket => graphs.get(ticket.graphId)?.latest === ticket;
  const reason = job => graphs.get(job.ticket.graphId) === job.state ? 'superseded' : 'closed';

  function pump() {
    if (active || !queue.size) return;
    const [state, job] = queue.entries().next().value;
    queue.delete(state); active = job;
    Promise.resolve().then(async () => {
      if (!current(job.ticket)) return finish(job, reason(job));
      try {
        const packet = await render(job.ticket);
        if (!current(job.ticket)) return finish(job, reason(job));
        if (!packet || packet.graph_id !== job.ticket.graphId || packet.revision !== job.ticket.revision || packet.dpi !== job.ticket.dpi)
          throw new Error('Renderer returned a mismatched preview');
        finish(job, 'ready', {packet});
      } catch (error) {
        finish(job, current(job.ticket) ? 'failed' : reason(job), current(job.ticket) ? {error} : {});
      }
    }).finally(() => {active = null; pump();});
  }
  function open(graphId) {
    if (typeof graphId !== 'string' || !graphId || graphs.has(graphId)) throw new Error('Invalid or already open graph');
    graphs.set(graphId, {latest:null});
  }
  function close(graphId) {
    const state = graphs.get(graphId);
    if (!state) return false;
    graphs.delete(graphId);
    if (queue.has(state)) {finish(queue.get(state),'closed'); queue.delete(state);}
    return true;
  }
  function request({graphId, revision, dpi}) {
    const state = graphs.get(graphId);
    if (!state || !Number.isSafeInteger(revision) || revision < 0 || !Number.isSafeInteger(dpi) || dpi < 50 || dpi > 300)
      throw new RangeError('Invalid preview request');
    const ticket = Object.freeze({graphId, revision, dpi, requestId:++sequence});
    if (state.latest && revision < state.latest.revision) return Promise.resolve({status:'stale', ticket});
    state.latest = ticket;
    return new Promise(resolve => {
      if (queue.has(state)) finish(queue.get(state),'superseded');
      // Replacing an existing Map key retains its FIFO position.
      queue.set(state,{state,ticket,resolve}); pump();
    });
  }
  // Recheck after any asynchronous decode, immediately before synchronous image+metadata commit.
  return {open,close,request,isCurrent:current};
}
