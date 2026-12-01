import { useRef } from 'react';
import { useShellConfig } from '../initFederation/ShellConfigProvider';
import { DrawerResizeHandle } from './DrawerResizeHandle';
import { useGuardianDrawer, useHandedAssistantBackground } from './GuardianContext';
import {
  useCloseRequestHandler,
  useDiscoveryEmitter,
  useMcpCallHandler,
  usePromptEmitter,
} from './guardianPostMessageHooks';
import { MIN_DRAWER_WIDTH, useDrawerWidth } from './useDrawerWidth';
import { useNavbarHeightEmitter } from './useNavbarHeightEmitter';

// Maps the shell product to the `source` value Guardian filters agents by:
// the lowercased product name with a `_ui` suffix (ARTESCA -> artesca_ui,
// RING -> ring_ui).
const sourceForProduct = (productName: string): string => `${productName.toLowerCase()}_ui`;

/**
 * Resizable up to a share of the window, and transparent: when Guardian drops its own background,
 * the console's — or the one the page on screen hands over (useAssistantBackground) — shows behind
 * it. Guardian is told the console navbar's height so its own bar can line up with it.
 */
export const GuardianDrawer = () => {
  // iframeRef and guardianOrigin live in the context so they can be reached from
  // outside this component (e.g. the MCP relay hooks below, and MCPRegistrar).
  const { isOpen, close, iframeRef, guardianOrigin, pendingPrompt, clearPendingPrompt } = useGuardianDrawer();
  const { config } = useShellConfig();
  const drawerRef = useRef<HTMLDivElement>(null);
  const { width, maxWidth, isDragging, onHandlePointerDown, onHandleKeyDown, resetWidth } = useDrawerWidth(drawerRef);
  const assistantBackground = useHandedAssistantBackground();

  const guardianSource = (config.guardianSource || sourceForProduct(config.productName));
  // iframe src carries the source suffix; the origin passed to the hooks does not.
  const iframeSrc = `${guardianOrigin}?source=${encodeURIComponent(guardianSource)}`;

  useDiscoveryEmitter(iframeRef, guardianOrigin);
  useMcpCallHandler(iframeRef, guardianOrigin);
  usePromptEmitter(iframeRef, guardianOrigin, pendingPrompt, clearPendingPrompt);
  useNavbarHeightEmitter(iframeRef, guardianOrigin);
  useCloseRequestHandler(guardianOrigin, close);

  return (
    <div
      ref={drawerRef}
      style={{
        position: 'relative',
        width: isOpen ? width : 0,
        height: '100%',
        transition: isDragging ? 'none' : 'width 0.25s ease',
        flexShrink: 0,
        isolation: 'isolate',
      }}
    >
      {assistantBackground && (
        <div
          key={assistantBackground}
          style={{ position: 'absolute', inset: 0, background: assistantBackground, backgroundAttachment: 'fixed' }}
        />
      )}
      {/* Clips the iframe while the drawer animates; the handle stays outside so it can straddle the edge. */}
      <div style={{ position: 'relative', width: '100%', height: '100%', overflow: 'hidden' }}>
        {/* The iframe would swallow the drag's pointer events once the pointer crosses it. */}
        <iframe
          ref={iframeRef}
          src={iframeSrc}
          title="Guardian AI Assistant"
          allow="clipboard-write"
          style={{
            width,
            height: '100%',
            border: 'none',
            background: 'transparent',
            pointerEvents: isDragging ? 'none' : undefined,
          }}
        />
      </div>
      {isOpen && (
        <DrawerResizeHandle
          role="separator"
          aria-orientation="vertical"
          aria-label="Resize the Guardian assistant"
          aria-valuenow={width}
          aria-valuemin={Math.min(MIN_DRAWER_WIDTH, maxWidth)}
          aria-valuemax={maxWidth}
          tabIndex={0}
          title="Drag to resize — double-click to reset"
          $dragging={isDragging}
          onPointerDown={onHandlePointerDown}
          onKeyDown={onHandleKeyDown}
          onDoubleClick={resetWidth}
        />
      )}
    </div>
  );
};
