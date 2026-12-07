package pe.eduescale.mobile.ui.files

import android.app.AlertDialog
import android.content.Context
import android.text.InputType
import android.widget.EditText
import android.widget.Toast

internal class SchoolFilePasswordDialog(
    private val context: Context,
    private val viewModel: SchoolFileImportViewModel,
) {
    private var dialog: AlertDialog? = null

    fun show(uri: String) {
        if (dialog?.isShowing == true) return
        val passwordInput =
            EditText(context).apply {
                inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
                setSingleLine(true)
                hint = "Contraseña"
            }
        val newDialog =
            AlertDialog
                .Builder(context)
                .setTitle("Archivo protegido")
                .setMessage("Escribe la contraseña para importar este archivo.")
                .setView(passwordInput)
                .setNegativeButton("Cancelar") { _, _ -> viewModel.clearPasswordRequest() }
                .setPositiveButton("Importar") { _, _ ->
                    viewModel.clearPasswordRequest()
                    val password = passwordInput.text.toString()
                    if (password.isEmpty()) {
                        Toast.makeText(context, "Ingresa la contraseña.", Toast.LENGTH_LONG).show()
                    } else {
                        viewModel.importFile(uri, password)
                    }
                }.setOnCancelListener { viewModel.clearPasswordRequest() }
                .create()
        dialog = newDialog
        newDialog.setOnDismissListener { dialog = null }
        newDialog.show()
    }
}
