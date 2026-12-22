import type { WebModelContextInitOptions } from '@mcp-b/global';

// @mcp-b/global reads these options while it is being imported, so this module must be imported before it.
const sameOriginOnly = { allowedOrigins: [window.location.origin] };

const options: WebModelContextInitOptions = {
  transport: { tabServer: sameOriginOnly, iframeServer: sameOriginOnly },
};

window.__webModelContextOptions = options;
