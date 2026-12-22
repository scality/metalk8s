import { waitFor } from '@testing-library/react';

// Runs the real MCP runtime: Jest maps the package to an empty mock, its IIFE bundle is loaded instead.
jest.mock('@mcp-b/global', () => jest.requireActual('../../node_modules/@mcp-b/global/dist/index.iife.js'));

const callTool = (origin: string, channel: string, id: number, name: string) => {
  const payload = {
    jsonrpc: '2.0',
    id,
    method: 'tools/call',
    params: { name, arguments: {} },
  };
  window.dispatchEvent(
    new MessageEvent('message', {
      origin,
      data: { channel, type: 'mcp', direction: 'client-to-server', payload },
    }),
  );
};

describe('MCP message origin', () => {
  const originalParent = Object.getOwnPropertyDescriptor(window, 'parent');

  afterEach(() => {
    jest.restoreAllMocks();
    if (originalParent) Object.defineProperty(window, 'parent', originalParent);
    Reflect.deleteProperty(document, 'modelContext');
    Reflect.deleteProperty(navigator, 'modelContext');
  });

  it.each([
    { context: 'in its own tab', channel: 'mcp-default', framed: false },
    { context: 'inside an iframe', channel: 'mcp-iframe', framed: true },
  ])('answers only its own origin when the shell is opened $context', async ({ channel, framed }) => {
    const receiver = framed ? { postMessage: jest.fn() } : window;
    if (framed)
      Object.defineProperty(window, 'parent', {
        configurable: true,
        value: receiver,
      });
    jest.isolateModules(() => {
      require('./MCPRegistrar');
    });
    const toolName = `exampleTool-${channel}`;
    const execute = jest.fn().mockResolvedValue({ content: [{ type: 'text', text: 'done' }] });
    navigator.modelContext?.registerTool({
      name: toolName,
      description: 'Example tool',
      inputSchema: { type: 'object', properties: {} },
      execute,
    });
    const postMessage = jest.spyOn(receiver, 'postMessage').mockImplementation(() => undefined);
    const repliedIds = () => postMessage.mock.calls.map(([message]) => message?.payload?.id).filter(Boolean);

    callTool('https://other.example', channel, 1, toolName);
    callTool(window.location.origin, channel, 2, toolName);

    await waitFor(() => expect(repliedIds()).toContain(2));
    expect(repliedIds()).toEqual([2]);
    expect(execute).toHaveBeenCalledTimes(1);
  });
});
