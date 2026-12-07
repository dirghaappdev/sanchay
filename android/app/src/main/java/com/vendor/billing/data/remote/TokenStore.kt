package com.vendor.billing.data.remote

import android.content.Context

object TokenStore {
    private const val PREFS_NAME = "sanchay_auth_prefs"
    private const val KEY_TOKEN = "jwt_token"

    @Volatile
    private var cachedToken: String? = null

    fun init(context: Context) {
        val prefs = context.applicationContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        cachedToken = prefs.getString(KEY_TOKEN, null)
    }

    fun getToken(): String? = cachedToken

    fun saveToken(context: Context, token: String?) {
        cachedToken = token
        val prefs = context.applicationContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
        prefs.edit().apply {
            if (token.isNullOrBlank()) remove(KEY_TOKEN) else putString(KEY_TOKEN, token)
        }.apply()
    }
}
