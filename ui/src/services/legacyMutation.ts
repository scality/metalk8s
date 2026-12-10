import type { InlineInput } from '@scality/core-ui';
import type { UseMutationResult } from '@tanstack/react-query';
import type { ComponentProps } from 'react';

/**
 * The react-query 3 `isLoading` that core-ui's `InlineInput` still reads; without it the field never
 * shows its saving state. Remove with the core-ui 0.237.0 bump.
 */
export const withLegacyIsLoading = <TData, TError, TVariables>(
  mutation: UseMutationResult<TData, TError, TVariables>,
) =>
  ({ ...mutation, isLoading: mutation.isPending }) as unknown as ComponentProps<typeof InlineInput>['changeMutation'];
