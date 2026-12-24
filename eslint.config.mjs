// Checks the panel (custom_components/cosa_local/frontend); it needs no build step.
import js from '@eslint/js';
import globals from 'globals';

export default [
  js.configs.recommended,
  {
    languageOptions: { globals: globals.browser },
    rules: { 'prefer-const': 'error', 'no-unused-expressions': 'off' },
  },
];
