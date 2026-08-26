package main

import (
	"context"
	"encoding/json"
	"fmt"
	"os/exec"
	goruntime "runtime"
	"strings"

	"github.com/sunnyme20/wiseanlytics/pkg/app"
	"github.com/wailsapp/wails/v2/pkg/runtime"
	"github.com/zalando/go-keyring"
)

// App struct
type App struct {
	ctx     context.Context
	desktop *app.DesktopApp
}

// NewApp creates a new App application struct
func NewApp() *App {
	return &App{}
}

// startup is called when the app starts. The context is saved
// so we can call the runtime methods. It delegates all backend
// initialisation to the reusable DesktopApp from the backend module.
func (a *App) startup(ctx context.Context) {
	a.ctx = ctx

	da, err := app.InitDesktop()
	if err != nil {
		fmt.Printf("WiseAnalytics: failed to initialise backend: %v\n", err)
		return
	}
	a.desktop = da
}

// shutdown is called when the app is shutting down.
func (a *App) shutdown(ctx context.Context) {
	if a.desktop != nil {
		a.desktop.Close()
	}
}

// ---------------------------------------------------------------------------
// Wails-bindable methods exposed to the frontend
// ---------------------------------------------------------------------------

// Greet returns a greeting for the given name.
func (a *App) Greet(name string) string {
	return fmt.Sprintf("Hello %s, welcome to WiseAnalytics!", name)
}

// Login authenticates the user against the external auth API.
// Returns the token response on success, or an error description.
func (a *App) Login(username, password string) (map[string]interface{}, error) {
	if a.desktop == nil {
		return nil, fmt.Errorf("backend not initialised")
	}
	resp, err := a.desktop.Login(username, password)
	if err != nil {
		return nil, err
	}

	// Refresh the cached user from the database
	user, err := a.desktop.LastUser()
	if err == nil {
		a.desktop.User = user
	}

	return map[string]interface{}{
		"access_token":  resp.AccessToken,
		"refresh_token": resp.RefreshToken,
		"token_type":    resp.TokenType,
	}, nil
}

// GetAppInfo returns basic application information.
func (a *App) GetAppInfo() map[string]string {
	if a.desktop == nil || a.desktop.Config == nil {
		return map[string]string{
			"name":    "WiseAnalytics",
			"version": "unknown",
			"env":     "unknown",
		}
	}
	return map[string]string{
		"name":    a.desktop.Config.App.Name,
		"version": a.desktop.Config.App.Version,
		"env":     a.desktop.Config.App.Environment,
	}
}

// CheckForUpdate checks the update manifest for a newer version and returns
// the update info (or updateAvailable=false when already up to date).
func (a *App) CheckForUpdate() (map[string]interface{}, error) {
	if a.desktop == nil || a.desktop.Update == nil {
		return nil, fmt.Errorf("backend not initialised")
	}
	info, err := a.desktop.Update.Check()
	if err != nil {
		return nil, err
	}
	data, err := json.Marshal(info)
	if err != nil {
		return nil, fmt.Errorf("marshal update info: %w", err)
	}
	var m map[string]interface{}
	if err := json.Unmarshal(data, &m); err != nil {
		return nil, fmt.Errorf("unmarshal update info: %w", err)
	}
	return m, nil
}

// DownloadUpdate downloads the given URL into destDir (defaults to Downloads)
// and returns the local path. The caller is expected to verify the checksum
// provided by CheckForUpdate.
func (a *App) DownloadUpdate(url, destDir string) (string, error) {
	if a.desktop == nil || a.desktop.Update == nil {
		return "", fmt.Errorf("backend not initialised")
	}
	return a.desktop.Update.Download(url, destDir)
}

// OpenDownload opens a local file/folder using the OS default handler
// (e.g. launch a downloaded installer).
func (a *App) OpenDownload(path string) error {
	if path == "" {
		return fmt.Errorf("empty path")
	}
	return openWithDefaultApp(path)
}

// openWithDefaultApp launches the OS default handler for the given path.
func openWithDefaultApp(path string) error {
	var cmd *exec.Cmd
	switch goruntime.GOOS {
	case "windows":
		cmd = exec.Command("rundll32", "url.dll,FileProtocolHandler", path)
	case "darwin":
		cmd = exec.Command("open", path)
	default:
		cmd = exec.Command("xdg-open", path)
	}
	if err := cmd.Start(); err != nil {
		return fmt.Errorf("open %s: %w", path, err)
	}
	return nil
}

// GetCurrentUser returns the last logged-in user as a map, or nil if none.
func (a *App) GetCurrentUser() map[string]interface{} {
	if a.desktop == nil || a.desktop.User == nil {
		return nil
	}
	return map[string]interface{}{
		"user_id":       a.desktop.User.UserId,
		"user_name":     a.desktop.User.UserName,
		"email":         a.desktop.User.Email,
		"access_token":  a.desktop.User.AccessToken,
		"refresh_token": a.desktop.User.RefreshToken,
		"created_at":    a.desktop.User.CreatedAt,
		"updated_at":    a.desktop.User.UpdatedAt,
	}
}

// GetAllUsers returns all saved users (user_id, user_name, email) from the local database.
func (a *App) GetAllUsers() ([]map[string]interface{}, error) {
	if a.desktop == nil {
		return nil, fmt.Errorf("backend not initialised")
	}
	users, err := a.desktop.GetAllUsers()
	if err != nil {
		return nil, err
	}
	result := make([]map[string]interface{}, 0, len(users))
	for _, u := range users {
		result = append(result, map[string]interface{}{
			"user_id":    u.UserId,
			"user_name":  u.UserName,
			"email":      u.Email,
			"created_at": u.CreatedAt,
			"updated_at": u.UpdatedAt,
		})
	}
	return result, nil
}

// QuickLogin validates a saved user's access token and logs them in if still valid.
func (a *App) QuickLogin(userID string) (map[string]interface{}, error) {
	if a.desktop == nil {
		return nil, fmt.Errorf("backend not initialised")
	}

	resp, user, err := a.desktop.QuickLogin(userID)
	if err != nil {
		return nil, err
	}

	// Cache the user in the desktop app
	a.desktop.User = user

	return map[string]interface{}{
		"access_token":  resp.AccessToken,
		"refresh_token": resp.RefreshToken,
		"token_type":    resp.TokenType,
		"user": map[string]interface{}{
			"user_id":   user.UserId,
			"user_name": user.UserName,
			"email":     user.Email,
		},
	}, nil
}

// GetInstruments returns all instruments stored in memory, in the same format
// as the external API response so the frontend can consume it unchanged.
func (a *App) GetInstruments() (map[string]interface{}, error) {
	if a.desktop == nil {
		return nil, fmt.Errorf("backend not initialised")
	}
	return a.desktop.GetInstruments(), nil
}

// GetOptionInstruments returns all option instruments stored in memory.
func (a *App) GetOptionInstruments() (map[string]interface{}, error) {
	if a.desktop == nil {
		return nil, fmt.Errorf("backend not initialised")
	}
	return a.desktop.GetOptionInstruments(), nil
}

// GetConfigJSON returns the full application configuration as a JSON string.
func (a *App) GetConfigJSON() string {
	if a.desktop == nil || a.desktop.Config == nil {
		return "{}"
	}
	return a.desktop.ConfigJSON()
}

// GetDatabaseStatus returns a map of connection statuses.
func (a *App) GetDatabaseStatus() map[string]string {
	if a.desktop == nil {
		return map[string]string{"status": "not initialised"}
	}
	return a.desktop.DatabaseStatus()
}

// ---------------------------------------------------------------------------
// Broker name normalisation helper
// ---------------------------------------------------------------------------

// normalizeBrokerName lowercases the broker name for consistent case-insensitive
// lookups across keyring, database, and marketconnector SDK.
func normalizeBrokerName(name string) string {
	return strings.ToLower(name)
}

// ---------------------------------------------------------------------------
// Broker operations (Wails-bound)
// ---------------------------------------------------------------------------

// BrokerLogin authenticates with a broker using credentials, stores the
// API key and access token in the OS keychain, and saves metadata to the DB.
func (a *App) BrokerLogin(userID, brokerName, apiKey, clientCode, password, totp string) (map[string]interface{}, error) {
	if a.desktop == nil {
		return nil, fmt.Errorf("backend not initialised")
	}
	return a.desktop.BrokerLogin(userID, normalizeBrokerName(brokerName), apiKey, clientCode, password, totp)
}

// BrokerLogout clears the broker's access token from the OS keychain.
// This does NOT remove the broker from the database — it only ends the session.
func (a *App) BrokerLogout(userID, brokerName string) error {
	if a.desktop == nil || a.desktop.Broker == nil {
		return fmt.Errorf("backend not initialised")
	}
	return a.desktop.Broker.ClearCredentials(userID, normalizeBrokerName(brokerName))
}

// BrokerRevoke removes a broker connection entirely — deletes the DB record
// and clears all keychain entries (API key + access token).
func (a *App) BrokerRevoke(userID, brokerName string) error {
	if a.desktop == nil || a.desktop.Broker == nil {
		return fmt.Errorf("backend not initialised")
	}
	return a.desktop.Broker.DeleteBroker(userID, normalizeBrokerName(brokerName))
}

// ListBrokers returns all saved broker connections for a given user.
func (a *App) ListBrokers(userID string) ([]map[string]interface{}, error) {
	if a.desktop == nil || a.desktop.Broker == nil {
		return nil, fmt.Errorf("backend not initialised")
	}
	brokers, err := a.desktop.Broker.ListBrokers(userID)
	if err != nil {
		return nil, err
	}
	result := make([]map[string]interface{}, 0, len(brokers))
	for _, b := range brokers {
		item := map[string]interface{}{
			"id":          b.ID,
			"user_id":     b.UserID,
			"broker_name": b.BrokerName,
			"client_id":   b.ClientID,
			"is_primary":  b.IsPrimary,
			"created_at":  b.CreatedAt,
			"updated_at":  b.UpdatedAt,
		}
		if b.ClientName != nil {
			item["client_name"] = *b.ClientName
		}
		result = append(result, item)
	}
	return result, nil
}

// ValidateBrokerSession checks if a stored broker session is still valid.
func (a *App) ValidateBrokerSession(userID, brokerName string) (map[string]interface{}, error) {
	if a.desktop == nil {
		return nil, fmt.Errorf("backend not initialised")
	}
	return a.desktop.ValidateBrokerSession(userID, normalizeBrokerName(brokerName))
}

// SetPrimaryBroker marks a broker as the primary for the user.
func (a *App) SetPrimaryBroker(userID, brokerName string) error {
	if a.desktop == nil {
		return fmt.Errorf("backend not initialised")
	}
	return a.desktop.SetPrimaryBroker(userID, normalizeBrokerName(brokerName))
}

// GetBrokerAPIKey retrieves the stored API key from the OS keychain.
func (a *App) GetBrokerAPIKey(userID, brokerName string) (string, error) {
	if a.desktop == nil || a.desktop.Broker == nil {
		return "", fmt.Errorf("backend not initialised")
	}
	return a.desktop.Broker.GetAPIKey(userID, normalizeBrokerName(brokerName))
}

// GetSavedBrokerAPIKey retrieves the saved broker API key using client code + broker name.
// Uses the keyring key format: {clientCode}/{brokerName}/api-key.
func (a *App) GetSavedBrokerAPIKey(brokerName, clientCode string) (string, error) {
	if a.desktop == nil {
		return "", fmt.Errorf("backend not initialised")
	}
	brokerName = normalizeBrokerName(brokerName)
	keyringKey := fmt.Sprintf("%s/%s/%s", clientCode, brokerName, "api-key")
	key, err := keyring.Get("wise-analytics", keyringKey)
	if err != nil {
		return "", fmt.Errorf("saved API key not found for %s/%s: %w", clientCode, brokerName, err)
	}
	return key, nil
}

// GetBrokerAccessToken retrieves the stored access token from the OS keychain.
func (a *App) GetBrokerAccessToken(userID, brokerName string) (string, error) {
	if a.desktop == nil || a.desktop.Broker == nil {
		return "", fmt.Errorf("backend not initialised")
	}
	return a.desktop.Broker.GetAccessToken(userID, normalizeBrokerName(brokerName))
}

// GetBrokerHoldings fetches holdings from the broker using the stored keychain credentials.
func (a *App) GetBrokerHoldings(userID, brokerName string) (map[string]interface{}, error) {
	if a.desktop == nil {
		return nil, fmt.Errorf("backend not initialised")
	}
	return a.desktop.GetHoldings(userID, normalizeBrokerName(brokerName))
}

// StartWSStream starts the broker WebSocket stream for a user and broker.
// Ticks are emitted to the frontend via runtime.EventsEmit("ws:tick", ...).
func (a *App) StartWSStream(userID, brokerName string) error {
	if a.desktop == nil || a.desktop.WS == nil {
		return fmt.Errorf("backend not initialised")
	}
	brokerName = normalizeBrokerName(brokerName)
	fmt.Printf("[WS] StartWSStream called for user=%s broker=%s\n", userID, brokerName)
	err := a.desktop.WS.StartBrokerStream(userID, brokerName, func(data interface{}) {
		if a.ctx != nil {
			runtime.EventsEmit(a.ctx, "ws:tick", data)
		}
	})
	if err != nil {
		fmt.Printf("[WS] StartWSStream FAILED: %v\n", err)
	} else {
		fmt.Printf("[WS] StartWSStream succeeded for broker=%s\n", brokerName)
	}
	return err
}

// StopWSStream stops the broker WebSocket stream.
func (a *App) StopWSStream(brokerName string) error {
	if a.desktop == nil || a.desktop.WS == nil {
		return fmt.Errorf("backend not initialised")
	}
	a.desktop.WS.StopBrokerStream(normalizeBrokerName(brokerName))
	return nil
}

// SubscribeWSSymbols subscribes symbols to the active WebSocket stream.
func (a *App) SubscribeWSSymbols(brokerName string, mode int, symbols []map[string]interface{}) ([]string, error) {
	if a.desktop == nil || a.desktop.WS == nil {
		return nil, fmt.Errorf("backend not initialised")
	}
	brokerName = normalizeBrokerName(brokerName)
	fmt.Printf("[WS] SubscribeWSSymbols called for broker=%s mode=%d symbols=%v\n", brokerName, mode, symbols)
	result, err := a.desktop.WS.SubscribeSymbols(brokerName, mode, symbols)
	if err != nil {
		fmt.Printf("[WS] SubscribeWSSymbols FAILED: %v\n", err)
	} else {
		fmt.Printf("[WS] SubscribeWSSymbols succeeded: %v\n", result)
	}
	return result, err
}

// UnsubscribeWSSymbols unsubscribes symbols from the active WebSocket stream.
func (a *App) UnsubscribeWSSymbols(brokerName string, symbols []map[string]interface{}) error {
	if a.desktop == nil || a.desktop.WS == nil {
		return fmt.Errorf("backend not initialised")
	}
	return a.desktop.WS.UnsubscribeSymbols(normalizeBrokerName(brokerName), symbols)
}

// IsWSStreamActive reports whether a broker WebSocket stream is active.
func (a *App) IsWSStreamActive(brokerName string) bool {
	if a.desktop == nil || a.desktop.WS == nil {
		return false
	}
	return a.desktop.WS.IsStreamActive(normalizeBrokerName(brokerName))
}

// GetHistoricalDataForSymbol fetches historical data for a symbol through the desktop service.
func (a *App) GetHistoricalDataForSymbol(userID, brokerName, symbolName, exchange, timeframe, fromDate, toDate string) (map[string]interface{}, error) {
	if a.desktop == nil {
		return nil, fmt.Errorf("backend not initialised")
	}
	return a.desktop.GetHistoricalDataForSymbol(userID, normalizeBrokerName(brokerName), symbolName, exchange, timeframe, fromDate, toDate)
}

// RunScreener runs the stock screener through the desktop screener service.
// OptionsJSON is a JSON string encoding all screener options:
//
//	{
//	  "filters": [{"indicator":"rsi","operator":">","value":70}, ...],
//	  "combine_by": "AND"|"OR",
//	  "group_names": ["NIFTY_50", ...],
//	  "filter_only_groups": true|false
//	}
func (a *App) RunScreener(userID, brokerName, optionsJSON string) ([]map[string]interface{}, error) {
	if a.desktop == nil {
		return nil, fmt.Errorf("backend not initialised")
	}
	return a.desktop.RunScreener(userID, normalizeBrokerName(brokerName), optionsJSON)
}

// RunBacktest runs a strategy backtest through the desktop backtest service.
// configJSON is a serialised BacktestConfig from the frontend.
// backtestName is the user-facing strategy name used for persistence.
// The service fetches historical data via the broker and sends it to the V2
// backtest API, returning the result.
func (a *App) RunBacktest(configJSON, userID, backtestName, brokerName, accessToken string) (map[string]interface{}, error) {
	if a.desktop == nil {
		return nil, fmt.Errorf("backend not initialised")
	}
	return a.desktop.RunBacktest(configJSON, userID, backtestName, normalizeBrokerName(brokerName), accessToken)
}

// GetBacktestResults retrieves all saved backtest results for the given user
// from the local SQLite database, ordered by most recent first.
func (a *App) GetBacktestResults(userID string) ([]map[string]interface{}, error) {
	if a.desktop == nil {
		return nil, fmt.Errorf("backend not initialised")
	}
	return a.desktop.GetBacktestResults(userID)
}

// DeleteBacktestResult removes a saved backtest result by its backtest_id (UUID) and user_id.
func (a *App) DeleteBacktestResult(backtestID, userID string) error {
	if a.desktop == nil {
		return fmt.Errorf("backend not initialised")
	}
	return a.desktop.DeleteBacktestResult(backtestID, userID)
}

// GetOptionChainOI fetches option chain open interest data through the desktop options service.
func (a *App) GetOptionChainOI(tradingSymbol, exchange string, noOfStrikes int8, brokerName, clientCode, expiry string) (map[string]interface{}, error) {
	if a.desktop == nil {
		return nil, fmt.Errorf("backend not initialised")
	}
	return a.desktop.GetOpenInterestJSON(tradingSymbol, exchange, noOfStrikes, normalizeBrokerName(brokerName), clientCode, expiry)
}

// GetOptionChain fetches the full option chain (CE + PE) through the desktop options service.
func (a *App) GetOptionChain(tradingSymbol, exchange string, noOfStrikes int8, brokerName, clientCode, expiry string) (map[string]interface{}, error) {
	if a.desktop == nil {
		return nil, fmt.Errorf("backend not initialised")
	}
	return a.desktop.GetOptionChainJSON(tradingSymbol, exchange, noOfStrikes, normalizeBrokerName(brokerName), clientCode, expiry)
}
