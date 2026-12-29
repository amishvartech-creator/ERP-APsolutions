import { Component } from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';

export default class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, errorMessage: '' };
  }

  static getDerivedStateFromError(error) {
    return {
      hasError: true,
      errorMessage: error?.message || 'An unexpected rendering error occurred.',
    };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="min-h-screen flex items-center justify-center bg-slate-50 dark:bg-slate-950 p-6">
          <div className="erp-card p-8 max-w-md w-full text-center space-y-4">
            <div className="mx-auto h-12 w-12 rounded-2xl bg-rose-100 text-rose-600 dark:bg-rose-950/60 flex items-center justify-center">
              <AlertTriangle className="h-6 w-6" />
            </div>
            <h2 className="text-lg font-bold text-slate-900 dark:text-white">
              Something went wrong
            </h2>
            <p className="text-xs text-slate-500">{this.state.errorMessage}</p>
            <button
              type="button"
              onClick={() => {
                this.setState({ hasError: false, errorMessage: '' });
                if (typeof this.props.onReset === 'function') {
                  this.props.onReset();
                } else {
                  window.location.assign('/dashboard');
                }
              }}
              className="inline-flex items-center gap-1.5 erp-gradient-navy text-white rounded-xl px-5 py-2 text-xs font-semibold cursor-pointer"
            >
              <RefreshCw className="h-3.5 w-3.5" /> Return to Dashboard
            </button>
          </div>
        </div>
      );
    }

    return this.props.children;
  }
}
